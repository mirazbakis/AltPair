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
LEFT_OUT = ("/Library/Caches", "/Library/SplashBoard", "/Library/Saved Application State", "/tmp", "/SystemData")
ABOUT = "altpair-backup.json"


class BackupError(Exception):
    pass


def save(session, bundle_id, name, target, progress=lambda files, size: None, stopped=lambda: False):
    """Writes the app's Documents and Library into the .zip `target`."""
    afc = services.app_container(session, bundle_id, False)
    files = size = 0
    try:
        with zipfile.ZipFile(target + ".part", "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            z.writestr(ABOUT, json.dumps({"bundle_id": bundle_id, "name": name}))
            waiting = ["/Documents", "/Library"]
            while waiting:
                folder = waiting.pop()
                try:
                    names = afc.read_dir(folder)
                except services.ServiceError:
                    continue
                if not names:
                    z.writestr(zipfile.ZipInfo(folder[1:] + "/"), b"")
                for entry in names:
                    if stopped():
                        raise BackupError("Stopped.")
                    path = folder + "/" + entry
                    if path in LEFT_OUT:
                        continue
                    kind = afc.info(path).get("st_ifmt")
                    if kind == "S_IFDIR":
                        waiting.append(path)
                    elif kind == "S_IFREG":
                        info = zipfile.ZipInfo(path[1:])
                        info.compress_type = zipfile.ZIP_DEFLATED
                        with z.open(info, "w", force_zip64=True) as out:
                            size += afc.copy_file(path, out)
                        files += 1
                        progress(files, size)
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
                with z.open(i) as f:
                    afc.write_file("/" + i.filename, f, i.file_size)
                progress(n, len(entries))
    finally:
        afc.close()
