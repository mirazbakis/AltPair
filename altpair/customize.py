# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Changes to an app before it is signed: its name, its Info.plist, parts taken
out, entitlements, and tweaks. The choices are AltLoad's (Customize)."""

import io
import json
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


# --- the choices ---------------------------------------------------------------------

# What the page sends as `changes`, by kind. Nothing set leaves the app as it is.
TEXTS = {"version": "CFBundleShortVersionString", "build": "CFBundleVersion"}
PICKS = {"minimum_os": ("12.0", "13.0", "14.0", "15.0", "16.0", "17.0", "18.0"),
         "appearance": ("Light", "Dark", "Automatic"), "liquid_glass": ("on", "off")}
SET = {
    "file_sharing": {"UIFileSharingEnabled": True, "LSSupportsOpeningDocumentsInPlace": True},
    "document_browser": {"UISupportsDocumentBrowser": True},
    "pro_motion": {"CADisableMinimumFrameDurationOnPhone": True},
    "game_mode": {"GCSupportsGameMode": True},
    "full_screen": {"UIRequiresFullScreen": True},
    "rotation": {"UISupportedInterfaceOrientations": ["UIInterfaceOrientation" + o for o in
                                                      ("Portrait", "LandscapeLeft", "LandscapeRight")]},
    "http": {"NSAppTransportSecurity": {"NSAllowsArbitraryLoads": True}},
    "hide_status_bar": {"UIStatusBarHidden": True, "UIViewControllerBasedStatusBarAppearance": False},
}
REMOVED = {"remove_device_limits": "UISupportedDevices", "remove_url_schemes": "CFBundleURLTypes",
           "remove_background": "UIBackgroundModes", "remove_hardware": "UIRequiredDeviceCapabilities"}
SWITCHES = tuple(SET) + tuple(REMOVED) + ("remove_watch", "in_root", "use_rpath", "into_extensions", "required",
                                           "replace_substrate", "hide_profile")
# Left out of shared settings: they only make sense for one app.
OWN_TO_AN_APP = ("version", "build", "remove_files", "drop_libraries")
FIXED_KEYS = ("CFBundleIdentifier", "CFBundleExecutable", "CFBundlePackageType")
LISTS = {"add_url_schemes": 60, "remove_files": 300, "drop_libraries": 500, "info_remove": 200}
# A profile decides these.
OWN_ENTITLEMENTS = ("application-identifier", "com.apple.developer.team-identifier")
SDK_26, SDK_18 = 0x1A0000, 0x120500


def _plain(value, depth=0):
    """Whether a value from JSON can go into a property list."""
    if isinstance(value, (str, bool)):
        return True
    if isinstance(value, int):
        return -1 << 63 <= value < 1 << 64
    if depth > 6:
        return False
    if isinstance(value, list):
        return all(_plain(v, depth + 1) for v in value)
    return isinstance(value, dict) and all(isinstance(k, str) and _plain(v, depth + 1) for k, v in value.items())


def _good(key, value):
    if key in TEXTS:
        return isinstance(value, str) and re.fullmatch(r"[0-9A-Za-z.+-]{1,40}", value) is not None
    if key in PICKS:
        return value in PICKS[key]
    if key in SWITCHES:
        return value is True
    if key in LISTS:
        return isinstance(value, list) and 0 < len(value) <= 200 and \
            all(isinstance(v, str) and 0 < len(v) <= LISTS[key] for v in value)
    if key == "info_set":
        return isinstance(value, dict) and 0 < len(value) <= 100 and _plain(value) and not set(value) & set(FIXED_KEYS)
    return key == "entitlements" and isinstance(value, dict) and 0 < len(value) <= 200 and _plain(value)


def valid(changes):
    return isinstance(changes, dict) and all(_good(k, v) for k, v in changes.items())


def clean(changes):
    return {k: v for k, v in changes.items() if _good(k, v)} if isinstance(changes, dict) else {}


def read_preset(data):
    """The choices another altpair shared."""
    try:
        found = json.loads(data.decode("utf-8-sig"))["altpair-customize"]
    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        found = None
    found = {k: v for k, v in clean(found).items() if k not in OWN_TO_AN_APP}
    if not found:
        raise CustomizeError("That file doesn't have altpair's customize settings.")
    return found


def read_entitlements(data):
    """The entitlements in a file, a property list."""
    try:
        found = plistlib.loads(data)
    except Exception:
        found = None
    if isinstance(found, dict):
        found = {k: v for k, v in found.items() if k not in OWN_ENTITLEMENTS}
    if not isinstance(found, dict) or not _good("entitlements", found):
        raise CustomizeError("That file has no entitlements altpair can use.")
    return found


def entitle(entitlements, changes):
    """Adds the chosen entitlements to those the profile gives."""
    entitlements.update({k: v for k, v in changes.get("entitlements", {}).items() if k not in OWN_ENTITLEMENTS})


# --- applying them --------------------------------------------------------------------

def apply(ipa, app, changes):
    """Changes the app. Tweaks come after this. Returns what to tell the user."""
    for path in changes.get("remove_files", ()):
        _remove(ipa, app, path)
    if changes.get("remove_watch"):
        for folder in ("Watch", "com.apple.WatchPlaceholder"):
            _remove(ipa, app, folder)
    info = dict(app.info)
    _change_info(info, changes)
    if info != app.info:
        ipa.write_info(app.dir, info)
    executable = "%s/%s" % (app.dir, app.executable)
    drop, glass = changes.get("drop_libraries", ()), changes.get("liquid_glass")
    if drop or glass:
        data = bytearray(whole(ipa, executable))
        if drop:
            _drop_libraries(data, set(drop))
        if glass:
            _change_sdk(data, glass == "on")
        ipa.put(executable, bytes(data), ipa.files[executable].mode)
    return []


def _remove(ipa, app, path):
    parts = path.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise CustomizeError("%s isn't a place in the app." % path)
    if path in ("Info.plist", app.executable):
        raise CustomizeError("The app can't work without %s, so it can't be removed." % path)
    target = "%s/%s" % (app.dir, path)
    gone = {p for p in ipa.files if p == target or p.startswith(target + "/")}
    ipa.files = {p: e for p, e in ipa.files.items() if p not in gone}
    ipa.order = [p for p in ipa.order if p not in gone]


def _change_info(info, changes):
    for key in changes.get("info_remove", ()):
        if key not in FIXED_KEYS:
            info.pop(key, None)
    info.update(changes.get("info_set", {}))
    for key, name in TEXTS.items():
        if key in changes:
            info[name] = changes[key]
    if "minimum_os" in changes:
        info["MinimumOSVersion"] = changes["minimum_os"]
    if "appearance" in changes:
        info["UIUserInterfaceStyle"] = changes["appearance"]
    for key, values in SET.items():
        if changes.get(key):
            info.update(values)
    for key, name in REMOVED.items():
        if changes.get(key):
            info.pop(name, None)
    if changes.get("liquid_glass") == "off":
        info["UIDesignRequiresCompatibility"] = True
    elif changes.get("liquid_glass") == "on":
        info.pop("UIDesignRequiresCompatibility", None)
    schemes = changes.get("add_url_schemes")
    if schemes:
        for s in schemes:
            if not re.fullmatch(r"[A-Za-z][A-Za-z0-9+.-]*", s):
                raise CustomizeError("%s can't be a URL scheme. It starts with a letter and has only letters, "
                                     "numbers, dots, plus signs and hyphens." % s)
        types = info.get("CFBundleURLTypes")
        info["CFBundleURLTypes"] = (list(types) if isinstance(types, list) else []) + [
            {"CFBundleTypeRole": "Editor", "CFBundleURLSchemes": list(schemes)}]


def _slices(data):
    """Where each 64-bit part of a Mach-O starts."""
    starts = [0]
    if len(data) > 8 and struct.unpack_from(">I", data)[0] == 0xCAFEBABE:
        count = min(struct.unpack_from(">I", data, 4)[0], 16)
        starts = [struct.unpack_from(">I", data, 8 + i * 20 + 8)[0] for i in range(count)]
    return [s for s in starts if s + 32 <= len(data) and struct.unpack_from("<I", data, s)[0] == 0xFEEDFACF]


def _commands(data, start):
    """(where, kind, size) of each load command of the part at `start`."""
    at = start + 32
    for _ in range(struct.unpack_from("<I", data, start + 16)[0]):
        if at + 8 > len(data):
            raise CustomizeError("The app's executable is damaged.")
        kind, size = struct.unpack_from("<II", data, at)
        if size < 8 or at + size > len(data):
            raise CustomizeError("The app's executable is damaged.")
        yield at, kind, size
        at += size


def _library(data, at, size):
    begin = at + struct.unpack_from("<I", data, at + 8)[0]
    return begin, bytes(data[begin:at + size]).split(b"\0")[0].decode("utf-8", "replace")


def _drop_libraries(data, names):
    """The command stays and points nowhere: taking it out would renumber the
    libraries after it."""
    for start in _slices(data):
        for at, kind, size in _commands(data, start):
            if kind not in LOADS or size <= 24:
                continue
            begin, name = _library(data, at, size)
            if name not in names:
                continue
            room = at + size - begin
            nowhere = next((n for n in (b"@loader_path/-", b"@rpath/-") if len(n) < room), None)
            if nowhere is None:
                raise CustomizeError("%s can't be taken out of this app." % name)
            struct.pack_into("<I", data, at, 0x80000018)
            data[begin:at + size] = nowhere.ljust(room, b"\0")


def _change_sdk(data, on):
    """iOS goes by the SDK an app says it was made with when it picks its design."""
    for start in _slices(data):
        for at, kind, size in _commands(data, start):
            where = {0x32: 16, 0x25: 12}.get(kind)      # LC_BUILD_VERSION, LC_VERSION_MIN_IPHONEOS
            if where is None or size < where + 4:
                continue
            sdk = struct.unpack_from("<I", data, at + where)[0]
            struct.pack_into("<I", data, at + where, max(sdk, SDK_26) if on else SDK_18 if sdk >= SDK_26 else sdk)


# --- looking inside -------------------------------------------------------------------

def inspect(path, more=False):
    """What the Customize screen shows of an IPA. `more`: also what it may use, and
    every file with its size (Inside the App)."""
    from .sign import bundle
    info = bundle.peek(path)
    with bundle.archive(path) as z:
        names = z.namelist()
        root = next(n[:-len("Info.plist")] for n in names if re.fullmatch(r"Payload/[^/]+\.app/Info\.plist", n))
        raw = plistlib.loads(z.read(root + "Info.plist"))
        executable = raw.get("CFBundleExecutable")
        files = set()
        for name in names:
            parts = name[len(root):].strip("/").split("/") if name.startswith(root) else [""]
            if parts[0]:
                deep = parts[0] in ("Frameworks", "PlugIns", "Extensions", "Watch", "AppClips")
                files.add("/".join(parts[:2 if deep else 1]))
        files -= {"Info.plist", executable, "_CodeSignature", "embedded.mobileprovision"}
        libraries, encrypted = [], False
        if isinstance(executable, str) and root + executable in names:
            with z.open(root + executable) as f:
                libraries, encrypted = _facts(f)
        extra = {}
        if more:
            extra = {"privacy": _privacy(raw), "minimum": str(raw.get("MinimumOSVersion") or ""),
                     "extensions": len({n.split("/PlugIns/", 1)[1].split("/")[0] for n in names if n.startswith(root + "PlugIns/")
                                        and ".appex/" in n}),
                     "all": [{"path": i.filename[len(root):], "size": i.file_size} for i in z.infolist()
                             if i.filename.startswith(root) and not i.is_dir()][:4000]}
    build = raw.get("CFBundleVersion")
    return {**extra, "name": info.name, "bundle_id": info.id, "version": info.version,
            "build": build if isinstance(build, str) else "", "files": sorted(files, key=str.casefold)[:1000],
            "libraries": [n for n in libraries if not n.startswith(("/System/", "/usr/lib/"))][:200],
            "encrypted": encrypted}


PRIVACY = {"Camera": "Camera", "Microphone": "Microphone", "PhotoLibrary": "Photos", "PhotoLibraryAdd": "Saving to Photos",
           "Contacts": "Contacts", "LocalNetwork": "Local network", "FaceID": "Face ID", "Motion": "Motion and fitness",
           "SpeechRecognition": "Speech recognition", "UserTracking": "Tracking across apps",
           "AppleMusic": "Media and Apple Music", "HealthShare": "Health data", "HealthUpdate": "Health data"}


def _privacy(info):
    """What iOS asks about for this app, in words people know."""
    out = {}
    for key, why in info.items():
        if key.startswith("NS") and key.endswith("UsageDescription"):
            bare = key[2:-len("UsageDescription")]
            name = PRIVACY.get(bare) or next((n for p, n in (("Location", "Location"), ("Calendars", "Calendars"), (
                "Reminders", "Reminders"), ("Bluetooth", "Bluetooth")) if bare.startswith(p)), bare)
            out.setdefault(name, str(why)[:300])
    return out


def pack(ipa, target):
    """Writes the app as it is now, unsigned."""
    with zipfile.ZipFile(target + ".part", "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for path in ipa.order:
            entry = ipa.files.get(path)
            if entry is None:
                continue
            info = zipfile.ZipInfo(path)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = ((0o120777 if entry.symlink else 0o100000 | entry.mode & 0o777) << 16)
            z.writestr(info, whole(ipa, path))
    os.replace(target + ".part", target)


def _facts(f):
    """The libraries a program loads, and whether the App Store still encrypts it.
    Only its start is read."""
    head = f.read(4096)
    if len(head) > 8 and struct.unpack_from(">I", head)[0] == 0xCAFEBABE:
        count = min(struct.unpack_from(">I", head, 4)[0], 16)
        wide = [struct.unpack_from(">I", head, 8 + i * 20 + 8)[0] for i in range(count)
                if struct.unpack_from(">I", head, 8 + i * 20)[0] == 0x0100000C]
        if not wide:
            return [], False
        left = wide[0] - len(head)
        if left < 0:
            return [], False
        while left:
            piece = f.read(min(left, 1 << 20))
            if not piece:
                return [], False
            left -= len(piece)
        head = f.read(4096)
    if not _slices(head[:32].ljust(33, b"\0")):
        return [], False
    size = struct.unpack_from("<I", head, 20)[0]
    if size > 16 << 20:
        return [], False
    if len(head) < 32 + size:
        head += f.read(32 + size - len(head))
    found, encrypted = [], False
    for at, kind, length in _commands(head, 0):
        if kind in LOADS and length > 24:
            name = _library(head, at, length)[1]
            if name not in found:
                found.append(name)
        elif kind == 0x2C and length >= 20:
            encrypted = struct.unpack_from("<I", head, at + 16)[0] != 0
    return found, encrypted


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

def add_tweaks(ipa, app, paths, how=None):
    """Puts the libraries, frameworks and resource bundles of `paths` ((file,
    its own name) of .dylib, .deb and .zip) into the app, and has it load the
    libraries. Returns what to tell the user."""
    how = how or {}
    notes, libraries = [], {}
    frameworks = app.dir + "/Frameworks/"
    place = app.dir + "/" if how.get("in_root") else frameworks
    for path, shown in paths:
        found = unpack(path, shown)
        loads = {n: d for n, d in found.items() if "/" not in n and n.endswith(".dylib")}
        if not found:
            raise CustomizeError("%s has nothing altpair can add." % shown)
        extensions = {n.split("/")[0] for n in found if n.split("/")[0].endswith(".appex")}
        if not loads and not extensions and not any(n.split("/")[0].endswith((".bundle", ".framework")) for n in found):
            raise CustomizeError("%s has no library for the app to load." % shown)
        for name, data in found.items():
            if name in loads or name.split("/")[0] in extensions:
                continue
            root = app.dir + "/" if name.split("/")[0].endswith(".bundle") else frameworks
            ipa.put(root + name, data, 0o755 if codesign.is_macho(data[:4]) else 0o644)
        for name in sorted(extensions):
            add_extension(ipa, app, name, {n: d for n, d in found.items() if n.startswith(name + "/")})
        libraries.update(loads)
    needs = False
    for name, data in libraries.items():
        if not codesign.is_macho(data[:4]):
            raise CustomizeError("%s isn't a library for iOS." % name)
        data, hooks, missing = relink(data, set(libraries), "@loader_path/Frameworks/" if how.get("in_root") else "@loader_path/")
        needs = needs or hooks
        for other in missing:
            notes.append("%s also needs %s, which isn't on this iPhone." % (name, other.rsplit("/", 1)[-1]))
        ipa.put(place + name, data, 0o755)
    if how.get("replace_substrate"):
        needs = True
        old = frameworks + SUBSTRATE.split("/")[0] + "/"
        ipa.files = {p: e for p, e in ipa.files.items() if not p.startswith(old)}
        ipa.order = [p for p in ipa.order if not p.startswith(old)]
    if needs and frameworks + SUBSTRATE not in ipa.files:
        for name, data in hooking_library().items():
            ipa.put(frameworks + name, data, 0o755 if codesign.is_macho(data[:4]) else 0o644)
        # The names older tweaks load it by.
        ipa.put(frameworks + "libsubstrate.dylib", ipa.files[frameworks + SUBSTRATE].data, 0o755)
    executable = "%s/%s" % (app.dir, app.executable)
    data, mode = whole(ipa, executable), ipa.files[executable].mode
    inside = "" if how.get("in_root") else "Frameworks/"
    if how.get("use_rpath") and libraries:
        data = add_rpath(data, "@executable_path/" + inside.rstrip("/"))
    for name in libraries:
        try:
            data, _ = handover.add_library(data, "@rpath/" + name if how.get("use_rpath")
                                           else "@executable_path/%s%s" % (inside, name), not how.get("required"))
        except handover.HandoverError as e:
            raise CustomizeError("%s can't be added: the app has no room for it." % name) from e
    if libraries:
        ipa.put(executable, data, mode)
    for b in ipa.bundles() if how.get("into_extensions") else ():
        if b.dir.startswith(app.dir + "/PlugIns/") and b.dir.endswith(".appex"):
            path = "%s/%s" % (b.dir, b.executable)
            part, kept = whole(ipa, path), ipa.files[path].mode
            try:
                for name in libraries:
                    part, _ = handover.add_library(part, "@executable_path/../../%s%s" % (inside, name))
                ipa.put(path, part, kept)
            except handover.HandoverError:
                notes.append("The tweaks weren't added to %s: it has no room for them." % b.name)
    log("customize: added %s" % ", ".join(libraries))
    return notes


def add_extension(ipa, app, name, files):
    """Puts an extension into the app, with an identifier under the app's."""
    try:
        info = plistlib.loads(files[name + "/Info.plist"])
        old = info["CFBundleIdentifier"]
        executable = info["CFBundleExecutable"]
    except Exception:
        raise CustomizeError("%s isn't a whole extension." % name)
    if not isinstance(old, str) or "%s/%s" % (name, executable) not in files:
        raise CustomizeError("%s isn't a whole extension." % name)
    if not old.startswith(app.id + "."):
        info["CFBundleIdentifier"] = "%s.%s" % (app.id, old.rsplit(".", 1)[-1])
        files = dict(files, **{name + "/Info.plist": plistlib.dumps(info, fmt=plistlib.FMT_BINARY)})
    for path, data in files.items():
        ipa.put("%s/PlugIns/%s" % (app.dir, path), data, 0o755 if codesign.is_macho(data[:4]) else 0o644)


def add_rpath(data, path):
    """Has the program look for libraries in `path` too."""
    try:
        return handover.add_command(data, 0x8000001C, struct.pack("<I", 12), path)[0]
    except handover.HandoverError as e:
        raise CustomizeError("The app has no room for these tweaks.") from e


def hooking_library():
    with open(os.path.join(os.path.dirname(__file__), "assets", "ellekit.zip"), "rb") as f:
        found = _zip(f.read())
    return {n: d for n, d in found.items() if n.startswith("CydiaSubstrate.framework/")}


def relink(data, together, hook="@loader_path/"):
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
                    new = hook + (SUBSTRATE if "framework" in old else "libsubstrate.dylib")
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
        # Not the extensions of a whole app that came along.
        at = next((i for i, p in enumerate(parts) if p.endswith((".framework", ".bundle", ".appex", ".app"))), None)
        if at is not None and parts[at].endswith(".app"):
            continue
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
