# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Changes to an app before it is signed: its name, and tweaks."""

import io
import os
import plistlib
import re
import struct
import tarfile
import zipfile

from . import handover
from .log import line as log
from .sign import codesign

LOADS = (0xC, 0x80000018, 0x8000001F, 0x20, 0x80000023)    # LC_LOAD_DYLIB and its variants
SUBSTRATE = "CydiaSubstrate.framework/CydiaSubstrate"
# What tweaks call the hooking library; ElleKit answers to all of them.
HOOKS = ("CydiaSubstrate", "libsubstrate.dylib", "libellekit.dylib", "libhooker.dylib", "libblackjack.dylib")
MOST = 512 << 20


class CustomizeError(Exception):
    pass


# --- the name ----------------------------------------------------------------------

def rename(ipa, app, name):
    """Gives the app `name` under its icon, in every language it has one in."""
    info = dict(app.info)
    info["CFBundleDisplayName"] = name
    ipa.write_info(app.dir, info)
    wanted = re.compile(re.escape(app.dir) + r"/[^/]+\.lproj/InfoPlist\.strings$")
    for path in [p for p in ipa.files if wanted.match(p)]:
        words = _strings(whole(ipa, path))
        if words is None or "CFBundleDisplayName" not in words:
            continue
        words["CFBundleDisplayName"] = name
        ipa.put(path, plistlib.dumps(words, fmt=plistlib.FMT_BINARY), ipa.files[path].mode)


def _strings(data):
    """An InfoPlist.strings: a property list, or the older "key" = "value"; text."""
    try:
        found = plistlib.loads(data)
        return dict(found) if isinstance(found, dict) else None
    except Exception:
        pass
    for encoding in ("utf-8-sig", "utf-16"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeError:
            continue
    else:
        return None
    pairs = re.findall(r'(?:"((?:[^"\\]|\\.)*)"|(\w+))\s*=\s*"((?:[^"\\]|\\.)*)"\s*;', text)
    plain = lambda s: s.replace('\\"', '"').replace("\\n", "\n").replace("\\\\", "\\")
    return {plain(a or b): plain(value) for a, b, value in pairs} or None


def whole(ipa, path):
    """All of an entry, also when only its start or its hash is in memory."""
    entry = ipa.files[path]
    if entry.raw is None:
        return entry.data
    with zipfile.ZipFile(ipa.path) as z, z.open(entry.raw) as f:
        return f.read()


# --- tweaks ------------------------------------------------------------------------

def add_tweaks(ipa, app, paths):
    """Puts the libraries, frameworks and resource bundles of `paths` ((file,
    its own name) of .dylib, .deb and .zip) into the app, and has it load the
    libraries. Returns what to tell the user."""
    notes, libraries = [], {}
    frameworks = app.dir + "/Frameworks/"
    for path, shown in paths:
        found = unpack(path, shown)
        loads = {n: d for n, d in found.items() if "/" not in n and n.endswith(".dylib")}
        if not found:
            raise CustomizeError("%s has nothing altpair can add." % shown)
        if not loads and not any(n.split("/")[0].endswith((".bundle", ".framework")) for n in found):
            raise CustomizeError("%s has no library for the app to load." % shown)
        for name, data in found.items():
            if name in loads:
                continue
            root = app.dir + "/" if name.split("/")[0].endswith(".bundle") else frameworks
            ipa.put(root + name, data, 0o755 if codesign.is_macho(data[:4]) else 0o644)
        libraries.update(loads)
    needs = False
    for name, data in libraries.items():
        if not codesign.is_macho(data[:4]):
            raise CustomizeError("%s isn't a library for iOS." % name)
        data, hooks, missing = relink(data, set(libraries))
        needs = needs or hooks
        for other in missing:
            notes.append("%s also needs %s, which isn't on this iPhone." % (name, other.rsplit("/", 1)[-1]))
        ipa.put(frameworks + name, data, 0o755)
    if needs and frameworks + SUBSTRATE not in ipa.files:
        for name, data in hooking_library().items():
            ipa.put(frameworks + name, data, 0o755 if codesign.is_macho(data[:4]) else 0o644)
        # The names older tweaks load it by.
        ipa.put(frameworks + "libsubstrate.dylib", ipa.files[frameworks + SUBSTRATE].data, 0o755)
    executable = "%s/%s" % (app.dir, app.executable)
    data, mode = whole(ipa, executable), ipa.files[executable].mode
    for name in libraries:
        try:
            data, _ = handover.add_library(data, "@executable_path/Frameworks/" + name)
        except handover.HandoverError as e:
            raise CustomizeError("%s can't be added: the app has no room for it." % name) from e
    if libraries:
        ipa.put(executable, data, mode)
    log("customize: added %s" % ", ".join(libraries))
    return notes


def hooking_library():
    with open(os.path.join(os.path.dirname(__file__), "assets", "ellekit.zip"), "rb") as f:
        found = _zip(f.read())
    return {n: d for n, d in found.items() if n.startswith("CydiaSubstrate.framework/")}


def relink(data, together):
    """Points a tweak at the hooking library inside the app. Returns the library,
    whether it hooks, and the libraries it needs that nobody has."""
    out, hooks, missing = bytearray(data), False, []
    starts = [0]
    if len(data) > 8 and struct.unpack_from(">I", data)[0] == 0xCAFEBABE:
        count = min(struct.unpack_from(">I", data, 4)[0], 16)
        starts = [struct.unpack_from(">I", data, 8 + i * 20 + 8)[0] for i in range(count)]
    for start in starts:
        if start + 32 > len(out) or struct.unpack_from("<I", out, start)[0] != 0xFEEDFACF:
            continue
        at = start + 32
        for _ in range(struct.unpack_from("<I", out, start + 16)[0]):
            if at + 8 > len(out):
                raise CustomizeError("The tweak is damaged.")
            kind, size = struct.unpack_from("<II", out, at)
            if size < 8 or at + size > len(out):
                raise CustomizeError("The tweak is damaged.")
            if kind in LOADS and size > 24:
                begin = at + struct.unpack_from("<I", out, at + 8)[0]
                old = bytes(out[begin:at + size]).split(b"\0")[0].decode("utf-8", "replace")
                base = old.rsplit("/", 1)[-1]
                new = None
                if base in HOOKS:
                    hooks = True
                    new = "@loader_path/" + (SUBSTRATE if "framework" in old else "libsubstrate.dylib")
                elif base in together and not old.startswith("@"):
                    new = "@loader_path/" + base
                elif old.startswith(("/Library/", "/var/", "/usr/local/")) or "/MobileSubstrate/" in old:
                    missing.append(old)
                if new and len(new) < at + size - begin:
                    out[begin:at + size] = new.encode().ljust(at + size - begin, b"\0")
            at += size
    return bytes(out), hooks, list(dict.fromkeys(missing))


def unpack(path, shown):
    with open(path, "rb") as f:
        data = f.read(MOST + 1)
    if len(data) > MOST:
        raise CustomizeError("%s is too large." % shown)
    ending = os.path.splitext(path)[1].lower()
    try:
        if ending == ".dylib":
            return {os.path.basename(shown): data}
        return _deb(data) if ending == ".deb" else _zip(data)
    except (zipfile.BadZipFile, tarfile.TarError, EOFError, OSError, ValueError, struct.error) as e:
        raise CustomizeError("%s can't be read: %s" % (shown, e)) from e


def _keep(files):
    """Of a package's files, the ones an app can use: {path: bytes}, a library by
    its name, a framework or bundle with what is in it."""
    out, size = {}, 0
    for name, read in files:
        parts = [p for p in name.split("/") if p not in ("", ".")]
        if not parts or ".." in parts or "__MACOSX" in parts or parts[-1] == ".DS_Store":
            continue
        at = next((i for i, p in enumerate(parts) if p.endswith((".framework", ".bundle"))), None)
        if at is None and not (parts[-1].endswith(".dylib") and not parts[-1].startswith("._")):
            continue
        data = read()
        size += len(data)
        if size > MOST:
            raise ValueError("it unpacks to too much")
        out["/".join(parts[at:]) if at is not None else parts[-1]] = data
    return out


def _zip(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return _keep((i.filename, lambda i=i: z.read(i)) for i in z.infolist() if not i.is_dir())


def _deb(data):
    if not data.startswith(b"!<arch>\n"):
        raise ValueError("it isn't a .deb")
    at = 8
    while at + 60 <= len(data):
        name = data[at:at + 16].decode("ascii", "replace").strip().rstrip("/")
        size = int(data[at + 48:at + 58].decode("ascii").strip())
        body = data[at + 60:at + 60 + size]
        if name.startswith("data.tar"):
            if name.endswith(".zst"):
                raise ValueError("it is packed with Zstandard, which altpair can't open. Use the .dylib")
            with tarfile.open(fileobj=io.BytesIO(body), mode="r:*") as t:
                return _keep((m.name, lambda m=m: t.extractfile(m).read()) for m in t if m.isfile())
        at += 60 + size + size % 2
    raise ValueError("it has no files")
