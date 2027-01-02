# altpair. Copyright (C) 2027 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Tools › Another iPhone: installs an app on someone else's iPhone on the same
Wi-Fi. Nothing of theirs is kept: the pairing is only in memory, and their Apple
ID's files are in a folder that goes when the install ends."""

import contextlib
import ipaddress
import os
import secrets
import threading

from . import accounts, awake, state
from .device import session as session_mod
from .log import line as log
from .pairing import flow, netinfo


class OtherError(Exception):
    pass


class Paired:
    def __init__(self, record, address):
        self.id, self.record, self.address = secrets.token_hex(6), record, address
        self.name = record.peer.name or "iPhone"


_lock = threading.Lock()
_paired = []


def devices():
    with _lock:
        return [{"id": p.id, "name": p.name, "address": p.address} for p in _paired]


def find(device_id):
    with _lock:
        return next((p for p in _paired if p.id == device_id), None)


def forget(device_id=""):
    """One pairing, or all of them."""
    with _lock:
        _paired[:] = [p for p in _paired if device_id and p.id != device_id]


def address(text):
    """An address typed by hand, "" for automatic."""
    text = str(text or "").strip()
    if not text:
        return ""
    try:
        found = ipaddress.IPv4Address(text)
        if not found.is_private or found.is_loopback:
            raise ValueError
        return str(found)
    except ValueError:
        raise OtherError("Enter an address like 192.168.1.20.")


def pair(where, tell, cancelled):
    """Waits for the other iPhone to pair. `tell(kind, value)` as in flow.run."""
    wifi = netinfo.discover()["wifi"]
    if wifi and where == wifi["addr"]:
        raise OtherError("That is this iPhone's own address. Enter the other one's.")
    release = awake.hold()
    try:
        record = flow.run(tell, cancelled, where)
    finally:
        release()
    found = Paired(record, where or record.address)
    with _lock:
        _paired[:] = [p for p in _paired if p.record.peer.udid != record.peer.udid or not record.peer.udid]
        _paired.append(found)
    return found


def connect(device, where="", port=0):
    """A session with the other iPhone, over Wi-Fi."""
    host = where or device.address
    if not host:
        raise OtherError("Enter the other iPhone's IP address: Settings › Wi-Fi › ⓘ.")
    tried = []
    for p in [port] if port else [session_mod.PAIRING_PORT] + session_mod.advertised_ports(address=host):
        if p in tried:
            continue
        tried.append(p)
        if session_mod.knock(host, p, 5) == session_mod.ANSWERED:
            return session_mod.Session(device.record, (host, p))
    log("other: no answer on %s" % ", ".join(map(str, tried)))
    raise OtherError("The other iPhone doesn't answer. Unlock it, and check that both are on the same Wi-Fi.")


@contextlib.contextmanager
def guest(email):
    """While this lasts, the Apple ID's identity, key and session are kept in a
    folder of their own, which is removed afterwards."""
    folder = os.path.join(state.home(), "guest-" + secrets.token_hex(6))
    os.makedirs(folder, mode=0o700)
    accounts.set_guest(email, folder)
    try:
        yield
    finally:
        accounts.set_guest(email, None)
        remove_folder(folder)


def remove_folder(folder):
    """File by file: shutil.rmtree can hang in a-Shell."""
    for base, folders, files in os.walk(folder, topdown=False):
        for name in files:
            with contextlib.suppress(OSError):
                os.remove(os.path.join(base, name))
        for name in folders:
            with contextlib.suppress(OSError):
                os.rmdir(os.path.join(base, name))
    with contextlib.suppress(OSError):
        os.rmdir(folder)


def clean():
    """What an install left behind when a-Shell was closed during it."""
    with contextlib.suppress(OSError):
        for name in os.listdir(state.home()):
            if name.startswith("guest-"):
                remove_folder(os.path.join(state.home(), name))
