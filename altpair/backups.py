# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""An app's data as a .zip, and back into the app."""

import json
import os
import zipfile

from .device import services

# Made again by the app or by iOS.
LEFT_OUT = ("/Library/Caches", "/Library/SplashBoard", "/Library/Saved Application State", "/tmp", "/SystemData",
            "/Library/altload-signin.json")     # a sign-in the app never took: it has a password
ABOUT = "altpair-backup.json"


class BackupError(Exception):
    pass


def _look(afc, path):
    """(kind, size, when it was changed, where a link points), or None when nothing
    is there. Anything else that goes wrong is raised: a file must never be missed."""
    try:
        info = afc.info(path)
    except services.ServiceError as e:
        if "AFC error 8 " in str(e):
            return None
        raise
    kind = info.get("st_ifmt")
    if kind not in ("S_IFDIR", "S_IFREG", "S_IFLNK"):
        return None     # sockets and the like: the app makes them again
    return (kind, int(info.get("st_size") or 0) if kind == "S_IFREG" else 0,
            "" if kind == "S_IFDIR" else info.get("st_mtime", ""), info.get("LinkTarget", ""))


def _walk(afc, stopped):
    """{path: what it is}, folders before what is in them."""
    found, waiting = {}, ["/Library", "/Documents"]
    while waiting:
        if stopped():
            raise BackupError("Stopped.")
        path = waiting.pop()
        if path in LEFT_OUT:
            continue
        entry = _look(afc, path)
        if entry is None:
            continue
        found[path] = entry
        if entry[0] == "S_IFDIR":
            waiting += sorted((path + "/" + n for n in afc.read_dir(path)), reverse=True)
    return found


def save(session, bundle_id, name, target, progress=lambda files, size: None, stopped=lambda: False):
    """Writes the app's Documents and Library into the .zip `target`, which is only
    there once every file is in it whole and the app changed none meanwhile."""
    afc = services.app_container(session, bundle_id, False)
    files = size = 0
    try:
        entries = _walk(afc, stopped)
        if "/Library" not in entries:
            raise BackupError("The app's data folder looks empty, so nothing was done.")
        with zipfile.ZipFile(target + ".part", "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            z.writestr(ABOUT, json.dumps({"bundle_id": bundle_id, "name": name}))
            for path, (kind, length, _, link) in entries.items():
                if stopped():
                    raise BackupError("Stopped.")
                if kind == "S_IFDIR":
                    z.writestr(zipfile.ZipInfo(path[1:] + "/"), b"")
                elif kind == "S_IFLNK":
                    info = zipfile.ZipInfo(path[1:])
                    info.external_attr = 0o120777 << 16
                    z.writestr(info, link)
                else:
                    info = zipfile.ZipInfo(path[1:])
                    info.compress_type = zipfile.ZIP_DEFLATED
                    with z.open(info, "w", force_zip64=True) as out:
                        copied = afc.copy_file(path, out)
                    if copied != length:
                        raise BackupError("%s wasn't saved whole." % path[1:])
                    size += copied
                    files += 1
                    progress(files, size)
        if _walk(afc, stopped) != entries:
            raise BackupError("The app was still saving things. Close it in the app switcher and try again.")
        with zipfile.ZipFile(target + ".part") as z:
            if z.testzip() is not None:
                raise BackupError("The backup couldn't be read back.")
        os.replace(target + ".part", target)
    finally:
        afc.close()
        if os.path.exists(target + ".part"):
            os.remove(target + ".part")
    return files, size


def about(path):
    try:
        with zipfile.ZipFile(path) as z:
            found = json.loads(z.read(ABOUT))
            if isinstance(found.get("bundle_id"), str):
                return found
    except (OSError, KeyError, ValueError, AttributeError, zipfile.BadZipFile):
        pass
    raise BackupError("That isn't a backup altpair made.")


def restore(session, bundle_id, path, progress=lambda done, total: None):
    """Puts a backup's files into the app, over the ones it has."""
    about(path)
    afc = services.app_container(session, bundle_id, False)
    made = set()

    def folder(name):
        current = ""
        for part in [p for p in name.split("/") if p]:
            current += "/" + part
            if current not in made:
                made.add(current)
                try:
                    afc.mkdir(current)
                except services.ServiceError:
                    pass

    try:
        with zipfile.ZipFile(path) as z:
            entries = [i for i in z.infolist() if i.filename != ABOUT]
            for i in entries:
                parts = i.filename.rstrip("/").split("/")
                if parts[0] not in ("Documents", "Library") or any(p in ("", ".", "..") for p in parts):
                    raise BackupError("That backup has a path that isn't the app's.")
            for n, i in enumerate(entries, 1):
                if i.is_dir():
                    folder(i.filename)
                    continue
                folder(i.filename.rsplit("/", 1)[0])
                if i.external_attr >> 16 & 0o170000 == 0o120000:
                    link = z.read(i).decode("utf-8", "replace")
                    # One into the old container would point nowhere.
                    if link and not link.startswith("/") and ".." not in link.split("/") and _look(afc, "/" + i.filename) is None:
                        afc.link(link, "/" + i.filename)
                    continue
                with z.open(i) as f:
                    afc.write_file("/" + i.filename, f, i.file_size)
                there = _look(afc, "/" + i.filename)
                if there is None or there[1] != i.file_size:
                    raise BackupError("%s didn't go back whole." % i.filename)
                progress(n, len(entries))
    finally:
        afc.close()
