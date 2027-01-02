# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Files chosen on the page (an IPA, a tweak, an icon, a certificate), kept in
uploads/ under names altpair makes."""

import os
import re
import secrets
import time

from . import state

MB = 1 << 20
# Kind: (endings, the largest size).
KINDS = {
    "ipa": ((".ipa",), 8192 * MB),
    "tweak": ((".dylib", ".deb", ".zip"), 256 * MB),
    "icon": ((".png", ".jpg", ".jpeg"), 20 * MB),
    "p12": ((".p12", ".pfx", ".pem", ".key"), 1 * MB),
    "settings": ((".json",), 4 * MB),
    "profile": ((".mobileprovision",), 1 * MB),
    "backup": ((".zip",), 8192 * MB),
    "config": ((".json", ".txt"), 64 * 1024),
    "entitlements": ((".plist", ".entitlements", ".xml"), 32 * 1024),
    "pairing": ((".plist", ".mobiledevicepairing", ".mobilepairing"), 256 * 1024),
}
NAME = re.compile(r"^(%s)-[0-9a-f]{16}\.[a-z0-9]{2,24}$" % "|".join(KINDS))


class UploadError(Exception):
    pass


def folder():
    return state.path("uploads")


def path(name, kind):
    """The file of an upload of this kind, or None."""
    if not isinstance(name, str) or not NAME.match(name) or not name.startswith(kind + "-"):
        return None
    found = os.path.join(folder(), name)
    return found if os.path.isfile(found) else None


def save(kind, original, length, read):
    """Writes `length` bytes that `read(n)` gives; the upload's name."""
    endings, most = KINDS.get(kind, ((), 0))
    ending = os.path.splitext(original)[1].lower()
    if ending not in endings:
        raise UploadError("Choose a file that ends in %s." % " or ".join(endings or (".ipa",)))
    if not 0 < length <= most:
        raise UploadError("That file is too large." if length > most else "That file is empty.")
    os.makedirs(folder(), mode=0o700, exist_ok=True)
    name = "%s-%s%s" % (kind, secrets.token_hex(8), ending)
    target = os.path.join(folder(), name)
    left = length
    try:
        with open(target + ".part", "wb") as f:
            os.chmod(target + ".part", 0o600)
            while left:
                piece = read(min(left, MB))
                if not piece:
                    raise UploadError("The file didn't arrive whole. Try again.")
                f.write(piece)
                left -= len(piece)
        os.replace(target + ".part", target)
    except BaseException:
        remove_file(target + ".part")
        raise
    return name


def remove_file(target):
    try:
        os.remove(target)
    except OSError:
        pass


def remove(name):
    if isinstance(name, str) and NAME.match(name):
        remove_file(os.path.join(folder(), name))


def clean(keep, older_than=24 * 3600):
    """Removes uploads no installed app uses. New ones may still be waiting for
    their install."""
    try:
        names = os.listdir(folder())
    except OSError:
        return
    for name in names:
        target = os.path.join(folder(), name)
        try:
            old = time.time() - os.path.getmtime(target) > older_than
        except OSError:
            continue
        if name not in keep and target not in keep and old:
            remove_file(target)
