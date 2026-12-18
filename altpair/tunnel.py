# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""WireGuard's loopback responder, derived from the verified a-Shell check."""

import base64
import errno
import hashlib
import os
import select
import socket
import struct
import sys
import threading
import time

# ---------------------------------------------------------------- crypto

M32 = 0xFFFFFFFF
P25519 = 2**255 - 19


def x25519(scalar, point):
    """RFC 7748's X25519 by the Montgomery ladder. Slow, but a handshake needs four."""
    k = bytearray(scalar)
    k[0] &= 248
    k[31] &= 127
    k[31] |= 64
    k = int.from_bytes(k, "little")
    x1 = int.from_bytes(point, "little") & ((1 << 255) - 1)
    x2, z2, x3, z3, swap = 1, 0, x1, 1, 0
    p = P25519
    for t in range(254, -1, -1):
        kt = (k >> t) & 1
        swap ^= kt
        if swap:
            x2, x3, z2, z3 = x3, x2, z3, z2
        swap = kt
        a = (x2 + z2) % p
        aa = a * a % p
        b = (x2 - z2) % p
        bb = b * b % p
        e = (aa - bb) % p
        c = (x3 + z3) % p
        d = (x3 - z3) % p
        da = d * a % p
        cb = c * b % p
        x3 = (da + cb) ** 2 % p
        z3 = x1 * (da - cb) ** 2 % p
        x2 = aa * bb % p
        z2 = e * (aa + 121665 * e) % p
    if swap:
        x2, z2 = x3, z3
    return (x2 * pow(z2, p - 2, p) % p).to_bytes(32, "little")


def public_key(private):
    return x25519(private, b"\x09" + b"\x00" * 31)


_IV = (0x6A09E667, 0xBB67AE85, 0x3C6EF372, 0xA54FF53A, 0x510E527F, 0x9B05688C, 0x1F83D9AB, 0x5BE0CD19)
_SIGMA = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15),
    (14, 10, 4, 8, 9, 15, 13, 6, 1, 12, 0, 2, 11, 7, 5, 3),
    (11, 8, 12, 0, 5, 2, 15, 13, 10, 14, 3, 6, 7, 1, 9, 4),
    (7, 9, 3, 1, 13, 12, 11, 14, 2, 6, 5, 10, 4, 0, 15, 8),
    (9, 0, 5, 7, 2, 4, 10, 15, 14, 1, 11, 12, 6, 8, 3, 13),
    (2, 12, 6, 10, 0, 11, 8, 3, 4, 13, 7, 5, 15, 14, 1, 9),
    (12, 5, 1, 15, 14, 13, 4, 10, 0, 7, 6, 3, 9, 2, 8, 11),
    (13, 11, 7, 14, 12, 1, 3, 9, 5, 0, 15, 4, 8, 6, 2, 10),
    (6, 15, 14, 9, 11, 3, 0, 8, 12, 2, 13, 7, 1, 4, 10, 5),
    (10, 2, 8, 4, 7, 6, 1, 5, 15, 11, 9, 14, 3, 12, 13, 0),
)


def _blake2s_compress(h, block, t, last):
    m = struct.unpack("<16I", block)
    v = list(h) + list(_IV)
    v[12] ^= t & M32
    v[13] ^= (t >> 32) & M32
    if last:
        v[14] ^= M32

    def g(a, b, c, d, x, y):
        v[a] = (v[a] + v[b] + x) & M32
        v[d] ^= v[a]
        v[d] = ((v[d] >> 16) | (v[d] << 16)) & M32
        v[c] = (v[c] + v[d]) & M32
        v[b] ^= v[c]
        v[b] = ((v[b] >> 12) | (v[b] << 20)) & M32
        v[a] = (v[a] + v[b] + y) & M32
        v[d] ^= v[a]
        v[d] = ((v[d] >> 8) | (v[d] << 24)) & M32
        v[c] = (v[c] + v[d]) & M32
        v[b] ^= v[c]
        v[b] = ((v[b] >> 7) | (v[b] << 25)) & M32

    for s in _SIGMA:
        g(0, 4, 8, 12, m[s[0]], m[s[1]])
        g(1, 5, 9, 13, m[s[2]], m[s[3]])
        g(2, 6, 10, 14, m[s[4]], m[s[5]])
        g(3, 7, 11, 15, m[s[6]], m[s[7]])
        g(0, 5, 10, 15, m[s[8]], m[s[9]])
        g(1, 6, 11, 12, m[s[10]], m[s[11]])
        g(2, 7, 8, 13, m[s[12]], m[s[13]])
        g(3, 4, 9, 14, m[s[14]], m[s[15]])
    for i in range(8):
        h[i] ^= v[i] ^ v[i + 8]


def blake2s_python(data, key=b"", size=32):
    """BLAKE2s in plain Python, for a Python built without it."""
    h = list(_IV)
    h[0] ^= 0x01010000 | (len(key) << 8) | size
    if key:
        data = key.ljust(64, b"\x00") + data
    n = len(data)
    pos = 0
    while n - pos > 64:
        pos += 64
        _blake2s_compress(h, data[pos - 64:pos], pos, False)
    _blake2s_compress(h, data[pos:].ljust(64, b"\x00"), n, True)
    return struct.pack("<8I", *h)[:size]


def _blake2s_hashlib(data, key=b"", size=32):
    return hashlib.blake2s(data, key=key, digest_size=size).digest()


# hashlib's is faster, and is what gets used when it is there and agrees with ours.
blake2s = blake2s_python


def hash_(*parts):
    return blake2s(b"".join(parts))


def hmac(key, data):
    """HMAC-BLAKE2s, as WireGuard has it (a 64-byte block)."""
    if len(key) > 64:
        key = blake2s(key)
    key = key.ljust(64, b"\x00")
    inner = blake2s(bytes(b ^ 0x36 for b in key) + data)
    return blake2s(bytes(b ^ 0x5C for b in key) + inner)


def kdf(n, key, data):
    """WireGuard's KDF: n outputs, chained."""
    prk = hmac(key, data)
    out, prev = [], b""
    for i in range(1, n + 1):
        prev = hmac(prk, prev + bytes([i]))
        out.append(prev)
    return out


def mac1(key, message):
    return blake2s(message, key=key, size=16)


def _chacha_block(key, counter, nonce):
    k = struct.unpack("<8I", key)
    n = struct.unpack("<3I", nonce)
    state = [0x61707865, 0x3320646E, 0x79622D32, 0x6B206574, *k, counter & M32, *n]
    x = list(state)

    def quarter(a, b, c, d):
        x[a] = (x[a] + x[b]) & M32
        x[d] ^= x[a]
        x[d] = ((x[d] << 16) | (x[d] >> 16)) & M32
        x[c] = (x[c] + x[d]) & M32
        x[b] ^= x[c]
        x[b] = ((x[b] << 12) | (x[b] >> 20)) & M32
        x[a] = (x[a] + x[b]) & M32
        x[d] ^= x[a]
        x[d] = ((x[d] << 8) | (x[d] >> 24)) & M32
        x[c] = (x[c] + x[d]) & M32
        x[b] ^= x[c]
        x[b] = ((x[b] << 7) | (x[b] >> 25)) & M32

    for _ in range(10):
        quarter(0, 4, 8, 12)
        quarter(1, 5, 9, 13)
        quarter(2, 6, 10, 14)
        quarter(3, 7, 11, 15)
        quarter(0, 5, 10, 15)
        quarter(1, 6, 11, 12)
        quarter(2, 7, 8, 13)
        quarter(3, 4, 9, 14)
    return struct.pack("<16I", *[(a + b) & M32 for a, b in zip(x, state)])


def _chacha_xor(key, nonce, data):
    out = bytearray()
    for i in range(0, len(data), 64):
        stream = _chacha_block(key, 1 + i // 64, nonce)
        chunk = data[i:i + 64]
        out += bytes(a ^ b for a, b in zip(chunk, stream))
    return bytes(out)


def _poly1305(key, message):
    r = int.from_bytes(key[:16], "little") & 0x0FFFFFFC0FFFFFFC0FFFFFFC0FFFFFFF
    s = int.from_bytes(key[16:], "little")
    p = (1 << 130) - 5
    acc = 0
    for i in range(0, len(message), 16):
        acc = (acc + int.from_bytes(message[i:i + 16] + b"\x01", "little")) * r % p
    return ((acc + s) & ((1 << 128) - 1)).to_bytes(16, "little")


def _tag(key, nonce, aad, cipher):
    one_time = _chacha_block(key, 0, nonce)[:32]
    pad = lambda b: b"\x00" * (-len(b) % 16)
    return _poly1305(one_time, aad + pad(aad) + cipher + pad(cipher) + struct.pack("<QQ", len(aad), len(cipher)))


def seal(key, counter, plain, aad=b""):
    """ChaCha20-Poly1305 (RFC 8439) with WireGuard's nonce: four zero bytes, then the counter."""
    nonce = b"\x00" * 4 + struct.pack("<Q", counter)
    cipher = _chacha_xor(key, nonce, plain)
    return cipher + _tag(key, nonce, aad, cipher)


def open_(key, counter, sealed, aad=b""):
    if len(sealed) < 16:
        return None
    nonce = b"\x00" * 4 + struct.pack("<Q", counter)
    cipher, tag = sealed[:-16], sealed[-16:]
    expected = _tag(key, nonce, aad, cipher)
    # Compared without stopping at the first difference.
    diff = 0
    for a, b in zip(expected, tag):
        diff |= a ^ b
    return None if diff else _chacha_xor(key, nonce, cipher)


def self_test():
    """Known answers for each piece. Returns the names of the ones that failed."""
    global blake2s
    failed = []

    def check(name, got, want):
        if got != want:
            failed.append(name)

    h = bytes.fromhex
    check("x25519 (RFC 7748 5.2)",
          x25519(h("a546e36bf0527c9d3b16154b82465edd62144c0ac1fc5a18506a2244ba449ac4"),
                 h("e6db6867583030db3594c1a424b15f7c726624ec26b3353b10a903a6d0ab1c4c")),
          h("c3da55379de9c6908e94ea4df28d084f32eccf03491c71f754b4075577a28552"))
    alice = h("77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a")
    bob = h("5dab087e624a8a4b79e17f8b83800ee66f3bb1292618b6fd1c2f8b27ff88e0eb")
    check("x25519 public key", public_key(alice), h("8520f0098930a754748b7ddcb43ef75a0dbf3a0d26381af4eba4a98eaa9b4e6a"))
    check("x25519 shared secret", x25519(alice, public_key(bob)),
          h("4a5d9d5ba4ce2de1728e3bf480350f25e07e21c947d19e3376f09b3c1e161742"))

    key32 = bytes(range(32))
    for name, got, want in (
        ("blake2s abc", blake2s_python(b"abc"), h("508c5e8c327c14e2e1a72ba34eeb452f37458b209ed63a294d999b4c86675982")),
        ("blake2s keyed", blake2s_python(b"", key32), h("48a8997da407876b3d79c0d92325ad3b89cbb754d86ab71aee047ad345fd2c49")),
    ):
        check(name, got, want)
    # Python's own, if it has one, must agree with ours on every length that matters.
    try:
        samples = [(bytes(range(n % 256)) * (n // 256 + 1))[:n] for n in (0, 1, 63, 64, 65, 127, 128, 129, 300)]
        if all(_blake2s_hashlib(d) == blake2s_python(d) and _blake2s_hashlib(d, key32, 16) == blake2s_python(d, key32, 16)
               for d in samples):
            blake2s = _blake2s_hashlib
        else:
            failed.append("blake2s (hashlib differs)")
    except (AttributeError, ValueError, TypeError):
        pass

    # From the standard library's HMAC (with OpenSSL's BLAKE2s), worked out on a Mac.
    check("hmac-blake2s", hmac(b"key", b"The quick brown fox jumps over the lazy dog"),
          h("f93215bb90d4af4c3061cd932fb169fb8bb8a91d0b4022baea1271e1323cd9a0"))
    check("hmac-blake2s, long key", hmac(b"k" * 100, b"abc"), h("48c572bfa6f272bba96d60226aa53ca79a866166219c30fe426b367bd3911cc1"))

    aead_key = bytes(range(0x80, 0xA0))
    nonce = h("070000004041424344454647")
    aad = h("50515253c0c1c2c3c4c5c6c7")
    text = (b"Ladies and Gentlemen of the class of '99: If I could offer you only one tip "
            b"for the future, sunscreen would be it.")
    cipher = _chacha_xor(aead_key, nonce, text)
    check("chacha20 (RFC 8439 2.8.2)", cipher[:16], h("d31a8d34648e60db7b86afbc53ef7ec2"))
    check("poly1305 tag (RFC 8439 2.8.2)", _tag(aead_key, nonce, aad, cipher), h("1ae10b594f09e26a7e902ecbd0600691"))
    box = seal(aead_key, 7, b"hello", b"x")
    check("seal and open", (open_(aead_key, 7, box, b"x"), open_(aead_key, 7, box, b"y")), (b"hello", None))
    return failed


# ---------------------------------------------------------------- the tunnel's end

# The same tunnel as AltLoad's own (core/src/loopback.rs), made to be public: the
# socket only listens on 127.0.0.1, and the tunnel can only reach this same iPhone.
SERVER_PRIVATE = "UI+sCDEketXDq6vOAidLe0mYiHogMh1TA2zg3CqlxEA="
CLIENT_PUBLIC = "ow01dGyrgRSrjln9bGb6fx0FwY5XKSVMTaoKQ2GDSkM="
OLDER_SERVER_PRIVATE = "iJU2L6Bg7SxuIwQujmilmLQuo84/LWwDeYk7GqH0e2k="
OLDER_CLIENT_PUBLIC = "rAkolwZ7R8FS6vLmxxb3BZSjBFKY21RrTbNP/T8c3hI="
PORT = 51820
OLDER_PORT = 51842
BIND_RETRY = 1.0
CONSTRUCTION = b"Noise_IKpsk2_25519_ChaChaPoly_BLAKE2s"
IDENTIFIER = b"WireGuard v1 zx2c4 Jason@zx2c4.com"


def b64(text):
    return base64.b64decode(text)


class Session:
    def __init__(self, their_index, send_key, recv_key):
        self.their_index = their_index
        self.send_key = send_key
        self.recv_key = recv_key
        self.send_counter = 0
        self.recv_max = 0
        self.recv_window = 0
        self.created = time.time()

    def accept_counter(self, c):
        """False for a counter seen before, or too old: WireGuard's 64-wide window."""
        if c > self.recv_max or (self.recv_max == 0 and self.recv_window == 0):
            shift = max(c - self.recv_max, 0)
            self.recv_window = 0 if shift >= 64 else (self.recv_window << shift) & (2**64 - 1)
            self.recv_window |= 1
            self.recv_max = c
            return True
        back = self.recv_max - c
        if back >= 64 or self.recv_window & (1 << back):
            return False
        self.recv_window |= 1 << back
        return True

    def seal_packet(self, packet):
        c = self.send_counter
        self.send_counter += 1
        return b"\x04\x00\x00\x00" + struct.pack("<I", self.their_index) + struct.pack("<Q", c) + seal(self.send_key, c, packet)


def tai64n():
    now = time.time()
    return struct.pack(">QI", 0x400000000000000A + int(now), int((now % 1) * 1e9))


def reflect(packet):
    """Swaps the two addresses of an IPv4 packet and drops the padding; None for anything else."""
    if len(packet) < 20 or packet[0] >> 4 != 4:
        return None
    total = struct.unpack(">H", packet[2:4])[0]
    if total < 20 or total > len(packet):
        return None
    packet = bytearray(packet[:total])
    packet[12:16], packet[16:20] = packet[16:20], packet[12:16]
    return bytes(packet)


class Responder:
    """The end of the tunnel that answers. `seen` counts what came, for the report."""

    def __init__(self, private_b64=None, peer_public_b64=None, port=PORT):
        if private_b64 is None and peer_public_b64 is None and port == OLDER_PORT:
            private_b64, peer_public_b64 = OLDER_SERVER_PRIVATE, OLDER_CLIENT_PUBLIC
        else:
            private_b64 = private_b64 or SERVER_PRIVATE
            peer_public_b64 = peer_public_b64 or CLIENT_PUBLIC
        self.private = b64(private_b64)
        self.public = public_key(self.private)
        self.peer_public = b64(peer_public_b64)
        self.mac1_key = hash_(b"mac1----", self.public)
        self.peer_mac1_key = hash_(b"mac1----", self.peer_public)
        self.sessions = {}
        self.last_timestamp = b"\x00" * 12
        self.pending = None
        self.last_initiation = 0.0
        self.seen = dict(datagrams=0, other=0, initiations=0, bad_server_key=0, wrong_client=0,
                         repeated=0, handshakes=0, transport=0, reflected=0, unknown_session=0, bad_packet=0)
        self.last_other = ""

    def handle(self, data, peer=None):
        """One datagram in; what to send back, or None."""
        self.seen["datagrams"] += 1
        kind = data[:1]
        if kind == b"\x01" and len(data) == 148:
            return self.initiation(data)
        if kind == b"\x02" and len(data) == 92:
            return self.response(data)
        if kind == b"\x04" and len(data) >= 32:
            return self.transport(data)
        self.seen["other"] += 1
        self.last_other = "%d bytes, first byte %d" % (len(data), data[0] if data else -1)
        return None

    def _free_index(self):
        while True:
            i = struct.unpack("<I", os.urandom(4))[0]
            if i not in self.sessions and not (self.pending and self.pending["index"] == i):
                return i

    def _keep(self, our_index, their_index, send_key, recv_key):
        now = time.time()
        self.sessions = {i: s for i, s in self.sessions.items() if now - s.created < 200}
        while len(self.sessions) >= 3:
            del self.sessions[min(self.sessions, key=lambda i: self.sessions[i].created)]
        self.sessions[our_index] = Session(their_index, send_key, recv_key)

    def initiation(self, msg):
        self.seen["initiations"] += 1
        if mac1(self.mac1_key, msg[:116]) != msg[116:132]:
            # Only a WireGuard whose peer has our public key gets this right.
            self.seen["bad_server_key"] += 1
            return None
        their_index = struct.unpack("<I", msg[4:8])[0]
        their_ephemeral = msg[8:40]
        enc_static, enc_time = msg[40:88], msg[88:116]
        c = hash_(CONSTRUCTION)
        h = hash_(c, IDENTIFIER)
        h = hash_(h, self.public)
        (c,) = kdf(1, c, their_ephemeral)
        h = hash_(h, their_ephemeral)
        c, k = kdf(2, c, x25519(self.private, their_ephemeral))
        their_static = open_(k, 0, enc_static, h)
        if their_static is None or their_static != self.peer_public:
            self.seen["wrong_client"] += 1
            return None
        h = hash_(h, enc_static)
        c, k = kdf(2, c, x25519(self.private, their_static))
        timestamp = open_(k, 0, enc_time, h)
        if timestamp is None:
            self.seen["wrong_client"] += 1
            return None
        if timestamp <= self.last_timestamp:
            self.seen["repeated"] += 1
            return None
        self.last_timestamp = timestamp
        h = hash_(h, enc_time)

        ephemeral = os.urandom(32)
        ephemeral_public = public_key(ephemeral)
        (c,) = kdf(1, c, ephemeral_public)
        h = hash_(h, ephemeral_public)
        (c,) = kdf(1, c, x25519(ephemeral, their_ephemeral))
        (c,) = kdf(1, c, x25519(ephemeral, their_static))
        c, tau, k = kdf(3, c, b"\x00" * 32)  # no preshared key
        h = hash_(h, tau)
        empty = seal(k, 0, b"", h)

        our_index = self._free_index()
        out = b"\x02\x00\x00\x00" + struct.pack("<II", our_index, their_index) + ephemeral_public + empty
        out += mac1(self.peer_mac1_key, out) + b"\x00" * 16
        # Initiator to responder is the first key, responder to initiator the second.
        recv_key, send_key = kdf(2, c, b"")
        self._keep(our_index, their_index, send_key, recv_key)
        self.seen["handshakes"] += 1
        return out

    def initiate(self):
        """A handshake from this side, for a WireGuard that still uses a session we don't have."""
        now = time.time()
        if now - self.last_initiation < 2:
            return None
        self.last_initiation = now
        our_index = self._free_index()
        ephemeral = os.urandom(32)
        ephemeral_public = public_key(ephemeral)
        c = hash_(CONSTRUCTION)
        h = hash_(c, IDENTIFIER)
        h = hash_(h, self.peer_public)
        (c,) = kdf(1, c, ephemeral_public)
        h = hash_(h, ephemeral_public)
        c, k = kdf(2, c, x25519(ephemeral, self.peer_public))
        enc_static = seal(k, 0, self.public, h)
        h = hash_(h, enc_static)
        c, k = kdf(2, c, x25519(self.private, self.peer_public))
        enc_time = seal(k, 0, tai64n(), h)
        h = hash_(h, enc_time)
        out = b"\x01\x00\x00\x00" + struct.pack("<I", our_index) + ephemeral_public + enc_static + enc_time
        out += mac1(self.peer_mac1_key, out) + b"\x00" * 16
        self.pending = dict(index=our_index, ephemeral=ephemeral, c=c, h=h)
        return out

    def response(self, msg):
        """WireGuard's answer to `initiate`. An empty packet goes back, as WireGuard only uses a session once something came through it."""
        pending = self.pending
        if mac1(self.mac1_key, msg[:60]) != msg[60:76] or not pending:
            return None
        if struct.unpack("<I", msg[8:12])[0] != pending["index"]:
            return None
        their_index = struct.unpack("<I", msg[4:8])[0]
        their_ephemeral = msg[12:44]
        (c,) = kdf(1, pending["c"], their_ephemeral)
        h = hash_(pending["h"], their_ephemeral)
        (c,) = kdf(1, c, x25519(pending["ephemeral"], their_ephemeral))
        (c,) = kdf(1, c, x25519(self.private, their_ephemeral))
        c, tau, k = kdf(3, c, b"\x00" * 32)
        h = hash_(h, tau)
        if open_(k, 0, msg[44:60], h) is None:
            return None
        self.pending = None
        send_key, recv_key = kdf(2, c, b"")
        self._keep(pending["index"], their_index, send_key, recv_key)
        self.seen["handshakes"] += 1
        return self.sessions[pending["index"]].seal_packet(b"")

    def transport(self, msg):
        our_index = struct.unpack("<I", msg[4:8])[0]
        counter = struct.unpack("<Q", msg[8:16])[0]
        session = self.sessions.get(our_index)
        if session is None:
            self.seen["unknown_session"] += 1
            return self.initiate()
        packet = open_(session.recv_key, counter, msg[16:])
        if packet is None or not session.accept_counter(counter):
            self.seen["bad_packet"] += 1
            return None
        self.seen["transport"] += 1
        if not packet:
            return None  # a keepalive
        packet = reflect(packet)
        if packet is None:
            return None
        self.seen["reflected"] += 1
        # Padded to a multiple of 16, as WireGuard senders do.
        return session.seal_packet(packet + b"\x00" * (-len(packet) % 16))


def handshake_self_test():
    """The responder against an initiator of the same code with the keys swapped, then a packet through."""
    app = Responder("AIIeeUDvk3NeAFJ9BWCQvPJize/9WZibMnGJ/0rt5k4=", "kHDoekeYhBvfW9a9UQ+UCmpbG423eejTjcjW+DT+JF0=")
    ours = Responder()
    stale = b"\x04" + b"\x00" * 47
    initiation = ours.handle(stale)
    if not initiation or len(initiation) != 148 or ours.handle(stale) is not None:
        return "no handshake started"
    response = app.handle(initiation)
    confirm = response and ours.handle(response)
    if not confirm or len(confirm) != 32 or app.handle(confirm) is not None:
        return "handshake not completed"
    packet = bytearray([0x45, 0, 0, 20, 0, 0, 0, 0, 64, 6, 0, 0, 10, 7, 0, 10, 10, 7, 0, 1]) + b"\x00" * 12
    sent = next(iter(app.sessions.values())).seal_packet(bytes(packet))
    back = ours.handle(sent)
    if not back:
        return "packet not answered"
    session = next(iter(app.sessions.values()))
    plain = open_(session.recv_key, struct.unpack("<Q", back[8:16])[0], back[16:])
    if plain is None or plain[12:20] != bytes([10, 7, 0, 1, 10, 7, 0, 10]):
        return "packet not swapped"
    return ""


def serve_port(port, stop_event, on_status=lambda *_: None):
    """Answer one loopback port, reopening a lost socket and retrying a busy port."""
    responder = Responder(port=port)
    while not stop_event.is_set():
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.bind(("127.0.0.1", port))
        except OSError as error:
            sock.close()
            on_status(port, "waiting for port: " + str(error))
            stop_event.wait(BIND_RETRY)
            continue
        sock.settimeout(0.5)
        on_status(port, "listening")
        last_active = None
        try:
            while not stop_event.is_set():
                try:
                    data, peer = sock.recvfrom(65535)
                except socket.timeout:
                    if last_active is not None and time.monotonic() - last_active > 15:
                        last_active = None
                        on_status(port, "listening")
                    continue
                except OSError as error:
                    on_status(port, "socket reopened: " + str(error))
                    break
                if peer[0] != "127.0.0.1":
                    continue
                authenticated_before = (responder.seen["handshakes"], responder.seen["transport"])
                reply = responder.handle(data, peer)
                authenticated = authenticated_before != (
                    responder.seen["handshakes"], responder.seen["transport"]
                )
                if authenticated:
                    last_active = time.monotonic()
                    on_status(port, "connected")
                elif reply and last_active is None:
                    on_status(port, "connecting")
                if reply:
                    try:
                        sock.sendto(reply, peer)
                    except OSError:
                        break
        finally:
            sock.close()


def serve_tunnels(stop_event, on_status=lambda *_: None):
    """Serve the current SideStore tunnel and AltLoad's older tunnel together."""
    workers = []
    for port in (PORT, OLDER_PORT):
        worker = threading.Thread(
            target=serve_port,
            args=(port, stop_event, on_status),
            name="altpair-wireguard-%d" % port,
            daemon=True,
        )
        worker.start()
        workers.append(worker)
    return workers


