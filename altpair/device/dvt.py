# altpair. Copyright (C) 2027 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Simulating the location through Apple's instruments service (the developer
disk image brings it). Message format read from jkcoxson/idevice (MIT): dvt
message, remote_server, location_simulation."""

import plistlib
import struct

SERVICE = ("com.apple.instruments.dtservicehub",)
CHANNEL = "com.apple.instruments.server.services.LocationSimulation"
MAGIC, CALL, FAILED = 0x1F3D5B79, 2, 4


class DvtError(Exception):
    pass


def archived(value):
    return plistlib.dumps({"$version": 100000, "$archiver": "NSKeyedArchiver", "$top": {"root": plistlib.UID(1)},
                           "$objects": ["$null", value]}, fmt=plistlib.FMT_BINARY)


def unarchived(data):
    """The text or number in an answer, for the log."""
    try:
        d = plistlib.loads(data)
        return str(d["$objects"][d["$top"]["root"].data])[:300]
    except Exception:
        return ""


def message(identifier, channel, method, arguments=()):
    """A call that wants an answer. Arguments: an int as it is, anything else archived."""
    body = b""
    for a in arguments:
        body += struct.pack("<I", 0x0A)
        if isinstance(a, int):
            body += struct.pack("<II", 3, a)
        else:
            data = archived(a)
            body += struct.pack("<II", 2, len(data)) + data
    aux = struct.pack("<4I", 496, 0, len(body), 0) + body if arguments else b""
    call = archived(method)
    payload = struct.pack("<BBBBIII", CALL, 0, 0, 0, len(aux), len(aux) + len(call), 0) + aux + call
    return struct.pack("<IIHHIIIiI", MAGIC, 32, 0, 1, len(payload), identifier, 0, channel, 1) + payload


class Location:
    """The iPhone keeps the location it is given while this is open."""

    def __init__(self, session):
        self.conn = session.connect(SERVICE)
        self.last = 0
        try:
            self._read()        # what the service can do; it speaks first
            self._call(0, "_requestChannelWithCode:identifier:", (1, CHANNEL))
        except BaseException:
            self.conn.close()
            raise

    def _read(self):
        """(identifier, whether it answers a call, type, data) of the next message."""
        parts = b""
        while True:
            head = self.conn.read_exact(32, 30)
            magic, size, part, count, length, identifier, turn, _, _ = struct.unpack("<IIHHIIIiI", head)
            if magic != MAGIC or size < 32 or length > 64 << 20:
                raise DvtError("the location service sent something else")
            if size > 32:
                self.conn.read_exact(size - 32, 30)
            if count > 1 and part == 0:
                continue        # the first of several is only a head
            parts += self.conn.read_exact(length, 30)
            if part == count - 1:
                break
        if len(parts) < 16:
            return identifier, turn > 0, 0, b""
        kind, aux = parts[0], struct.unpack_from("<I", parts, 4)[0]
        return identifier, turn > 0, kind, parts[16 + aux:]

    def _call(self, channel, method, arguments=()):
        self.last += 1
        self.conn.write_all(message(self.last, channel, method, arguments))
        while True:
            identifier, answers, kind, data = self._read()
            if answers and identifier == self.last:
                if kind == FAILED:
                    raise DvtError("the iPhone refused that. %s" % unarchived(data))
                return

    def set(self, latitude, longitude):
        self._call(1, "simulateLocationWithLatitude:longitude:", (float(latitude), float(longitude)))

    def clear(self):
        self._call(1, "stopLocationSimulation")

    def close(self):
        self.conn.close()
