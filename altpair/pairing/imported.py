# altpair. Copyright (C) 2027 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Pair › Import Pairing File: a file made on a computer, with a RemotePairing
record, a lockdown record, or both; and what apps are given of it."""

import plistlib

from .. import ashell, state
from ..device import lockdown
from . import flow, identity

REMOTE = ("public_key", "private_key", "identifier")


class ImportError_(Exception):
    pass


def parse(data):
    """(PairingRecord or None, lockdown dict or None), or why the file can't be
    used, before it replaces a good one."""
    if not data.strip():
        raise ImportError_("That file is empty. If it's in iCloud Drive, open it in Files once so it downloads, "
                           "then import it again.")
    try:
        found = plistlib.loads(data)
    except Exception:
        found = None
    if not isinstance(found, dict):
        raise ImportError_("That file isn't a pairing file. Pick the .plist or .mobiledevicepairing file made for "
                           "this iPhone.")
    locked = {k: found[k] for k in lockdown.KEYS if found.get(k)}
    locked = locked if all(k in locked for k in lockdown.REQUIRED) else None
    remote = None
    if all(found.get(k) for k in REMOTE):
        remote = identity.PairingRecord.from_bytes(data)
    if remote is None and locked is None:
        keys = lockdown.REQUIRED if any(k in found for k in lockdown.REQUIRED) else REMOTE
        missing = ", ".join(k for k in keys if not found.get(k))
        if not missing:
            raise ImportError_("The pairing file's keys couldn't be read. Make a new one and import it again.")
        raise ImportError_("That pairing file is missing %s. Make a new one and import it again." % missing)
    return remote, locked


def save(data):
    """Keeps what the file holds. A record it doesn't have stays as it was."""
    remote, locked = parse(data)
    if locked is not None:
        # Read before saving, so a broken one never replaces a good one.
        lockdown.context(locked)
        state.write_private(lockdown.path(), lockdown.xml(locked))
        lockdown.note(None, True)
    if remote is not None:
        state.write_private(flow.record_path(), remote.to_xml())
    return remote, locked


def paired():
    return flow.load_record() is not None or lockdown.load() is not None


def ios_major():
    try:
        return int((ashell.ios_version() or "").split(".")[0])
    except ValueError:
        return 0


class ForApps:
    """The pairing file apps get. `legacy` is the one older apps read: below
    iOS 27 the lockdown record, when there is one."""

    def __init__(self, remote, legacy):
        self.remote, self.legacy = remote, legacy

    def remote_only_xml(self):
        return self.remote or self.legacy


def for_apps(udid=""):
    record, locked = flow.load_record(), lockdown.load()
    remote = record.remote_only_xml() if record is not None else None
    old = None
    if locked is not None:
        if udid and not locked.get("UDID"):
            locked = dict(locked, UDID=udid)
        old = lockdown.xml(locked)
    if remote is None and old is None:
        return None
    major = ios_major()
    legacy = old if old and (remote is None or 0 < major < 27) else remote
    return ForApps(remote, legacy)
