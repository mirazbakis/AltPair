# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Signs AltStore, SideStore and the others in with the Apple ID used to
install them. A small library (assets/AltLoadSignIn.dylib, source in
assets/src) is added to the app before signing; after the install the
sign-in is left in the app's Library folder, and the library moves it into
the app's own Keychain and database the first time the app opens, then
deletes the file.

An Apple ID and password alone are not a sign-in to these apps: SideStore also
wants Apple's token, the anisette identity it was made for, the certificate,
and an active team. All of it comes from the sign-in that signed the app."""

import base64
import json
import os
import struct

from . import client_config

LIBRARY_NAME = "AltLoadSignIn.dylib"
FILE = "Library/altload-signin.json"

MH_MAGIC_64 = 0xFEEDFACF
FAT_MAGIC = 0xCAFEBABE
HEADER = 32
LC_SEGMENT_64 = 0x19
LC_LOAD_WEAK_DYLIB = 0x80000018


# Servers on SideStore's own list, which are the only ones it keeps using.
SIDESTORE_SERVERS = frozenset("https://" + host for host in (
    "ani.sidestore.io", "ani.sidestore.app", "ani.sidestore.zip", "ani.846969.xyz", "new.ani.sidestore.io",
    "mac-ani.jkcoxson.com", "ani.jkcoxson.com", "win.ani.sidestore.io", "ani.npeg.us", "anisette.wedotstud.io",
    "ani.xu30.top", "ani.owoellen.rocks", "ani.idevicehacked.com", "ani.neoarz.com", "ani3server.fly.dev",
    "ani.jaydenha.uk", "anisette.crystall1ne.dev", "omni.ethxn.xyz", "ani.sjwon0368.dpdns.org",
    "ani.uwucloud.fun", "anisette.lillq.me"))
# For a server SideStore doesn't list: an identity gives the same machine on
# every server with the same Apple library (anisette.py).
SIDESTORE_FALLBACK = "https://mac-ani.jkcoxson.com"
CLIENT_INFO = "<MacBookPro13,3> <Mac OS X;26.6;25F84> <com.apple.AuthKit/1 (com.apple.akd/1.0)>"
USER_AGENT = "akd/1.0 CFNetwork/811.5.4 Darwin/16.7.0"
# In the executable of SideStore builds that sign in with Apple's token alone.
TOKEN_MARK = b"appleIDXcodeToken"


class HandoverError(Exception):
    pass


def library():
    with open(os.path.join(os.path.dirname(__file__), "assets", LIBRARY_NAME), "rb") as f:
        return f.read()


def taker(bundle_id):
    """(Keychain service or None, home folder in the container), or None
    when the app takes no sign-in. Works with or without the team ID that
    signing adds to the identifier."""
    bid = (bundle_id or "").lower()

    def is_(base):
        return bid == base or bid.startswith(base + ".")

    if is_("com.rileytestut.altstore"):
        return ("com.rileytestut.AltStore", "")
    if is_("com.sidestore.sidestore"):
        return ("com.SideStore.SideStore", "")
    if is_("com.mirazbakis.catalyst"):
        return ("com.mirazbakis.Catalyst", "")
    if is_("com.kdt.livecontainer"):
        return ("com.SideStore.SideStore", "Documents/SideStore/")
    if is_("com.mirazbakis.altload"):
        return (None, "")
    return None


def _u32(data, at):
    if at + 4 > len(data):
        raise HandoverError("The app's executable is cut short.")
    return struct.unpack_from("<I", data, at)[0]


def _add_to_slice(data, start, end, path, kind_added, fields):
    """Adds a load command with `path` to the thin Mach-O in data[start:end].
    `fields`: what comes before the path. False when it is there already."""
    if _u32(data, start) != MH_MAGIC_64:
        raise HandoverError("The app's executable isn't a 64-bit one.")
    count = _u32(data, start + 16)
    size = _u32(data, start + 20)
    cmds_end = start + HEADER + size
    room = end
    at = start + HEADER
    raw = path.encode()
    for _ in range(count):
        kind = _u32(data, at)
        length = _u32(data, at + 4)
        if length < 8 or at + length > cmds_end or cmds_end > end:
            raise HandoverError("The app's executable is damaged.")
        if kind == LC_SEGMENT_64:
            for i in range(_u32(data, at + 64)):
                offset = _u32(data, at + 72 + i * 80 + 48)
                if offset > 0:
                    room = min(room, start + offset)
        elif kind == kind_added:
            name = at + _u32(data, at + 8)
            if bytes(data[name:at + length]).split(b"\0")[0] == raw:
                return False
        at += length
    length = (8 + len(fields) + len(raw) + 1 + 7) // 8 * 8
    if at != cmds_end or cmds_end + length > room or any(data[cmds_end:cmds_end + length]):
        raise HandoverError("The app's executable has no room for the sign-in library.")
    command = struct.pack("<2I", kind_added, length) + fields + raw
    command += b"\0" * (length - len(command))
    data[cmds_end:cmds_end + length] = command
    struct.pack_into("<I", data, start + 16, count + 1)
    struct.pack_into("<I", data, start + 20, size + length)
    return True


def add_library(executable, path, weak=True):
    """The executable (bytes) with the library added to every 64-bit slice,
    and whether anything changed. Not `weak`: the app doesn't open without it."""
    return add_command(executable, LC_LOAD_WEAK_DYLIB if weak else 0xC, struct.pack("<4I", 24, 2, 0x10000, 0x10000), path)


def add_command(executable, kind, fields, path):
    data = bytearray(executable)
    if len(data) >= 8 and struct.unpack_from(">I", data, 0)[0] == FAT_MAGIC:
        count = min(struct.unpack_from(">I", data, 4)[0], 16)
        added = False
        for i in range(count):
            offset, size = struct.unpack_from(">II", data, 8 + i * 20 + 8)
            if offset + size > len(data):
                raise HandoverError("The app's executable is cut short.")
            if _u32(data, offset) == MH_MAGIC_64:
                added |= _add_to_slice(data, offset, offset + size, path, kind, fields)
        return bytes(data), added
    added = _add_to_slice(data, 0, len(data), path, kind, fields)
    return bytes(data), added


def prepare(ipa, main, bundles):
    """Adds the library to an unpacked app before it is signed. False when
    this app takes no sign-in, "token" when Apple's token is enough for it,
    and True when it also needs the password."""
    found = taker(main.id)
    if found is None:
        return False
    service, home = found
    if service is None:
        return True
    if not home:
        target, load_path = main, "@executable_path/Frameworks/" + LIBRARY_NAME
        frameworks = main.dir + "/Frameworks"
    else:
        # LiveContainer's built-in SideStore, an app inside its Frameworks folder.
        frameworks = main.dir + "/Frameworks"
        target = next((b for b in bundles if (b.id or "").lower() == "com.sidestore.sidestore"
                       and b.dir.startswith(frameworks + "/")), None)
        if target is None:
            return False
        load_path = "@loader_path/../" + LIBRARY_NAME
    exe_path = "%s/%s" % (target.dir, target.executable)
    entry = ipa.files.get(exe_path)
    if entry is None:
        raise HandoverError("The app names no executable.")
    whole = entry.data
    if entry.streamed is not None:
        # A thin executable is kept as its first bytes and signed from the
        # archive: read it whole, as it is about to change.
        import zipfile
        with zipfile.ZipFile(ipa.path) as z, z.open(entry.raw) as f:
            whole = f.read()
    data, added = add_library(whole, load_path)
    if added:
        ipa.put("%s/%s" % (frameworks, LIBRARY_NAME), library(), 0o755)
        ipa.put(exe_path, data, entry.mode)
    return "token" if TOKEN_MARK in whole else True


def sidestore_settings(server, serial):
    """SideStore's settings: this iPhone is registered, and what it signs in
    with is set to what altpair signed in with. It must not move to another server by itself: one on another Apple library
    makes a new identity, which ends the sign-in."""
    server = (server or "").strip().rstrip("/")
    return {
        "isDeviceRegistered": True,
        "menuAnisetteURL": server if server in SIDESTORE_SERVERS else SIDESTORE_FALLBACK,
        "useOnDeviceAnisette": False,
        "disableAnisetteRotation": True,
        "customAnisetteClientInfo": client_config.get("clientInfo") or CLIENT_INFO,
        "customAnisetteUserAgent": client_config.get("userAgent") or USER_AGENT,
        # The one the identity has, or Apple takes it for another device.
        "customAnisetteSerialNumber": serial,
    }


def team_type(team):
    """ALTTeamType's numbers."""
    if team.free:
        return 1
    return {"Individual": 2, "Company/Organization": 3, "In-House": 3}.get(team.kind, 0)


def gather(bundle_id, gs, account, team, cert, password, person):
    """Everything the app needs to be signed in, from the session that signed
    it. `person` is what Apple's viewDeveloper says, {} when it didn't."""
    from .sign import p12
    found = taker(bundle_id)
    if found is None:
        raise HandoverError("This app doesn't take a sign-in.")
    given = {"service": found[0], "email": account.email, "password": password or None}
    if found[0] is None:
        return given
    text = lambda key, other="": person.get(key) if isinstance(person.get(key), str) and person.get(key) else other
    given["person"] = {"id": text("personId", team.id), "firstName": text("firstName", account.first_name),
                       "lastName": text("lastName", account.last_name)}
    given["team"] = {"id": team.id, "name": team.name, "type": team_type(team)}
    if cert is not None and cert.machine_id:
        given["certificate"] = base64.b64encode(p12.pkcs12(cert.der, cert.key, cert.machine_id, "altpair")).decode()
        given["certificatePassword"] = cert.machine_id
    # AltStore asks its AltServer for anisette data and has no use for a token.
    identity = gs.anisette
    if found[0] != "com.rileytestut.AltStore" and account.xcode_token and account.adsid and identity.adi_pb:
        given.update(token=account.xcode_token, adsid=account.adsid,
                     identifier=base64.b64encode(identity.keychain_id).decode(),
                     adiPb=base64.b64encode(identity.adi_pb).decode(),
                     settings=sidestore_settings(identity.via, identity.serial()))
    return given


def payload(bundle_id, given):
    found = taker(bundle_id)
    if found is None:
        raise HandoverError("This app doesn't take a sign-in.")
    return "/" + found[1] + FILE, json.dumps(given).encode()


def hand_over(session, bundle_id, given):
    """Leaves the sign-in in the installed app, for it to take when it
    first opens."""
    from .device import services
    path, data = payload(bundle_id, given)
    afc = services.app_container(session, bundle_id, False)
    try:
        current = ""
        for part in [p for p in path.rsplit("/", 1)[0].split("/") if p]:
            current += "/" + part
            try:
                afc.mkdir(current)
            except services.ServiceError:
                pass
        afc.write_file(path, _Bytes(data), len(data))
    finally:
        afc.close()


class _Bytes:
    def __init__(self, data):
        self.data = data

    def read(self, n):
        piece, self.data = self.data[:n], self.data[n:]
        return piece
