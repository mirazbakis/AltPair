# altpair. Copyright (C) 2027 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""The way in with a pairing file made on a computer: its lockdown record.
A session with lockdownd (TLS with the record's host certificate), its
heartbeat, and CoreDeviceProxy, which speaks the same CDTunnel as the
RemotePairing route. Protocol read from jkcoxson/idevice (MIT).

No VPN is needed: lockdownd is reached from this iPhone's own Wi-Fi or Personal
Hotspot address, over an IPv6 socket that carries IPv4 and is tied to lo0
(zhosix described this in the ldprobe research note)."""

import os
import plistlib
import re
import secrets
import socket
import ssl
import struct
import sys
import threading
import time

from .. import state
from ..log import line as log
from ..pairing import netinfo
from . import tls_psk

PORT = 62078
CORE_DEVICE_PROXY = "com.apple.internal.devicecompute.CoreDeviceProxy"
HEARTBEAT = "com.apple.mobile.heartbeat"
REQUIRED = ("DeviceCertificate", "HostCertificate", "HostPrivateKey", "RootCertificate", "HostID", "SystemBUID")
KEYS = REQUIRED + ("RootPrivateKey", "EscrowBag", "WiFiMACAddress", "UDID")
# Darwin's, which Python does not name.
IPV6_BOUND_IF = 125
TIMEOUT = 8


class LockdownError(Exception):
    pass


class Unknown(LockdownError):
    """The iPhone doesn't know this pairing file."""


def path():
    return state.path("lockdown.plist")


def load():
    """The saved lockdown record (a dict), or None."""
    try:
        with open(path(), "rb") as f:
            record = plistlib.load(f)
    except Exception:
        return None
    return record if isinstance(record, dict) and all(record.get(k) for k in REQUIRED) else None


def xml(record):
    return plistlib.dumps({k: record[k] for k in KEYS if record.get(k) is not None}, fmt=plistlib.FMT_XML)


# --- reaching lockdownd ------------------------------------------------------------

def local_address():
    """This iPhone's address on Wi-Fi (en…) or, without it, on its Personal
    Hotspot (bridge…), or None."""
    text, _ = netinfo.run_ifconfig()
    found = []
    for i in netinfo.parse_ifconfig(text):
        m = re.fullmatch(r"(en|bridge)(\d+)", i["name"])
        if m:
            found += [(m.group(1) != "en", int(m.group(2)), e["addr"]) for e in i["inet"]
                      if not e["addr"].startswith(("169.254.", "127."))]
    return min(found)[2] if found else None


def connect_own(address, port, timeout=TIMEOUT):
    """From `address`, one of this device's own, to itself, over lo0."""
    mapped = "::ffff:" + address
    s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
    try:
        s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        if sys.platform in ("darwin", "ios"):
            try:
                lo0 = socket.if_nametoindex("lo0")
            except (OSError, AttributeError):
                lo0 = 1
            s.setsockopt(socket.IPPROTO_IPV6, IPV6_BOUND_IF, lo0)
        s.settimeout(timeout)
        s.bind((mapped, 0))
        s.connect((mapped, port))
    except BaseException:
        s.close()
        raise
    return s


# The address it last failed from: asked again once the network changes.
_failed = None
_possible = (0.0, False)


def worth_trying(address):
    return bool(address) and address != _failed


def note(address, worked):
    global _failed, _possible
    _failed = None if worked else address
    _possible = (0.0, False)


def direct_possible():
    """Whether altpair can try to connect with no VPN. Asked for by the page
    every second, so the network is read at most every 10."""
    global _possible
    at, answer = _possible
    if time.monotonic() - at > 10:
        answer = load() is not None and worth_trying(local_address())
        _possible = (time.monotonic(), answer)
    return answer


class Way:
    """Where a tunnel opens with the lockdown record: `address` is this
    device's own (direct, no VPN) or the loopback VPN's."""

    def __init__(self, record, address, direct):
        self.record, self.address, self.direct = record, address, direct

    def connect(self, port):
        if self.direct:
            return connect_own(self.address, port)
        return socket.create_connection((self.address, port), timeout=TIMEOUT)


# --- the protocol -------------------------------------------------------------------

class TlsStream:
    """TLS over a connected socket, read by one thread while another writes
    (an SSLSocket allows no such thing)."""

    def __init__(self, sock, context):
        self.sock = sock
        self.lock, self.sending = threading.Lock(), threading.Lock()
        self.incoming, self.outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
        self.tls = context.wrap_bio(self.incoming, self.outgoing)
        self.buffer = b""
        while True:
            try:
                self.tls.do_handshake()
                break
            except ssl.SSLWantReadError:
                self._flush()
                self._receive()
        self._flush()

    def _flush(self):
        with self.sending:
            with self.lock:
                data = self.outgoing.read()
            if data:
                self.sock.sendall(data)

    def _receive(self):
        data = self.sock.recv(1 << 16)
        if not data:
            raise tls_psk.TlsError("the iPhone closed the connection")
        with self.lock:
            self.incoming.write(data)

    def read(self):
        """Some bytes, as the RemotePairing tunnel's reader gives them."""
        if self.buffer:
            data, self.buffer = self.buffer, b""
            return data
        try:
            while True:
                with self.lock:
                    try:
                        data = self.tls.read(1 << 16)
                    except ssl.SSLWantReadError:
                        data = None
                if data:
                    return data
                if data == b"":
                    raise tls_psk.TlsError("the iPhone closed the connection")
                self._flush()
                self._receive()
        except (OSError, ssl.SSLError) as e:
            raise tls_psk.TlsError(str(e)) from e

    def read_exact(self, n):
        data = b""
        while len(data) < n:
            data += self.read()
        self.buffer = data[n:] + self.buffer
        return data[:n]

    def write(self, data):
        try:
            view = memoryview(data)
            while view:
                with self.lock:
                    n = self.tls.write(view)
                view = view[n:]
                self._flush()
        except (OSError, ssl.SSLError) as e:
            raise tls_psk.TlsError(str(e)) from e


class Plain:
    def __init__(self, sock):
        self.sock = sock

    def write(self, data):
        self.sock.sendall(data)

    def read_exact(self, n):
        data = b""
        while len(data) < n:
            more = self.sock.recv(n - len(data))
            if not more:
                raise LockdownError("lockdownd closed the connection")
            data += more
        return data


def send(stream, value):
    body = plistlib.dumps(value, fmt=plistlib.FMT_XML)
    stream.write(struct.pack(">I", len(body)) + body)


def receive(stream):
    n = struct.unpack(">I", stream.read_exact(4))[0]
    if not 0 < n <= 4 << 20:
        raise LockdownError("lockdownd sent a bad length")
    try:
        answer = plistlib.loads(stream.read_exact(n))
    except Exception as e:
        raise LockdownError("lockdownd sent no property list") from e
    if not isinstance(answer, dict):
        raise LockdownError("lockdownd sent no dictionary")
    return answer


def request(stream, value):
    send(stream, dict(value, Label="altpair"))
    answer = receive(stream)
    error = answer.get("Error")
    if error:
        if error in ("InvalidHostID", "InvalidPairRecord", "MissingPairRecord"):
            raise Unknown("The iPhone doesn't accept this pairing file (%s). Make a new one and import it again."
                          % error)
        raise LockdownError("lockdownd: %s" % error)
    return answer


def context(record):
    """TLS with the record's host certificate. The records of older iPhones are
    signed in ways OpenSSL refuses by default."""
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    c.check_hostname = False
    c.verify_mode = ssl.CERT_NONE
    c.set_ciphers("DEFAULT:@SECLEVEL=0")
    # load_cert_chain only reads files.
    base = state.path(".tls-%s" % secrets.token_hex(6))
    try:
        state.write_private(base + ".crt", bytes(record["HostCertificate"]))
        state.write_private(base + ".key", bytes(record["HostPrivateKey"]))
        c.load_cert_chain(base + ".crt", base + ".key")
    except (ssl.SSLError, TypeError, ValueError) as e:
        raise LockdownError("The pairing file's certificates or keys couldn't be read.") from e
    finally:
        for name in (base + ".crt", base + ".key"):
            try:
                os.remove(name)
            except OSError:
                pass
    return c


def start_service(way, name, port=PORT):
    """The stream of a lockdownd service, and its socket."""
    tls = context(way.record)
    sock = way.connect(port)
    try:
        answer = request(Plain(sock), {"Request": "StartSession", "HostID": way.record["HostID"],
                                       "SystemBUID": way.record["SystemBUID"]})
        if not answer.get("EnableSessionSSL"):
            raise LockdownError("lockdownd offered no encrypted session")
        answer = request(TlsStream(sock, tls), {"Request": "StartService", "Service": name})
    finally:
        sock.close()
    if not isinstance(answer.get("Port"), int):
        raise LockdownError("lockdownd named no port for %s" % name)
    sock = way.connect(answer["Port"])
    try:
        return (TlsStream(sock, tls) if answer.get("EnableServiceSSL") else Plain(sock)), sock
    except BaseException:
        sock.close()
        raise


# iOS closes what a host opened unless its heartbeat is answered, and keeps one
# heartbeat for each pairing: the tunnels share it.
_beats = {}
_beats_lock = threading.Lock()


class Heartbeat:
    def __init__(self, way):
        self.key = (way.record["HostID"], way.address)
        with _beats_lock:
            found = _beats.get(self.key)
            if found is None:
                stream, sock = start_service(way, HEARTBEAT)
                sock.settimeout(None)
                found = _beats[self.key] = [sock, 0]
                threading.Thread(target=self._answer, args=(stream,), daemon=True, name="heartbeat").start()
            found[1] += 1

    def _answer(self, stream):
        try:
            while True:
                if "Interval" in receive(stream):
                    send(stream, {"Command": "Polo"})
        except (OSError, LockdownError, tls_psk.TlsError) as e:
            log("device: heartbeat ended: %s" % e)
        with _beats_lock:
            _beats.pop(self.key, None)

    def close(self):
        with _beats_lock:
            found = _beats.get(self.key)
            if found is None:
                return
            found[1] -= 1
            if found[1] <= 0:
                _beats.pop(self.key)
                try:
                    found[0].shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                found[0].close()
