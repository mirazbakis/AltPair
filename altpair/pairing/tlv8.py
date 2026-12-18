# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
# Copyright (c) 2026 BariStore contributors
# Modified by Miraz Bakis, 2026
"""TLV8 as Apple's pair-setup uses it: one byte type, one byte length, values
over 255 bytes split into fragments of the same type (joined when decoding)."""

METHOD = 0
IDENTIFIER = 1
SALT = 2
PUBLIC_KEY = 3
PROOF = 4
ENCRYPTED_DATA = 5
STATE = 6
ERROR = 7
SIGNATURE = 10
INFO = 17


def encode(entries):
    out = bytearray()
    for kind, value in entries:
        value = bytes(value)
        if not value:
            out += bytes((kind, 0))
            continue
        for i in range(0, len(value), 255):
            chunk = value[i:i + 255]
            out += bytes((kind, len(chunk))) + chunk
    return bytes(out)


def decode(data):
    out = {}
    pos = 0
    while pos + 2 <= len(data):
        kind, length = data[pos], data[pos + 1]
        end = pos + 2 + length
        if end > len(data):
            raise ValueError("truncated TLV8")
        out[kind] = out.get(kind, b"") + bytes(data[pos + 2:end])
        pos = end
    if pos != len(data):
        raise ValueError("trailing byte in TLV8")
    return out
