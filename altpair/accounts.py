# altpair. Copyright (C) 2027 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""The saved Apple IDs. Each has a folder of its own under accounts/, named by
a hash of the address, with its session (account.plist), signing key and
anisette identities. The checked one signs new installs."""

import glob
import hashlib
import json
import os
import plistlib
import threading

from . import state

_lock = threading.RLock()
_guests = {}        # an Apple ID used once, for someone else's iPhone: its folder (other.py)


def _clean(email):
    return str(email or "").strip().lower()


def _key(email):
    return hashlib.sha256(_clean(email).encode("utf-8")).hexdigest()


def set_guest(email, folder):
    with _lock:
        if folder:
            _guests[_clean(email)] = folder
        else:
            _guests.pop(_clean(email), None)


def is_guest(email):
    return _clean(email) in _guests


def folder(email):
    if is_guest(email):
        return _guests[_clean(email)]
    return os.path.join(state.home(), "accounts", _key(email))


def _read():
    try:
        d = json.loads(state.read_text("accounts.json") or "{}")
    except ValueError:
        d = {}
    d = d if isinstance(d, dict) else {}
    order = d.get("order") if isinstance(d.get("order"), list) else []
    return [e for e in order if isinstance(e, str) and e], d.get("default") if isinstance(d.get("default"), str) else ""


def _write(order, default):
    state.write_private(state.path("accounts.json"), json.dumps({"order": order, "default": default}))


def emails():
    """Every signed-in Apple ID, in the order they were added."""
    migrate()
    return [e for e in _read()[0] if os.path.isfile(os.path.join(folder(e), "account.plist"))]


def default():
    saved = emails()
    chosen = _read()[1]
    return chosen if chosen in saved else (saved[0] if saved else "")


def add(email):
    """Lists an Apple ID that just signed in and makes it the one that signs."""
    email = _clean(email)
    with _lock:
        order = _read()[0]
        if email not in order:
            order.append(email)
        _write(order, email)


def use(email):
    email = _clean(email)
    with _lock:
        if email not in emails():
            return False
        _write(_read()[0], email)
    return True


def forget(email):
    """Removes the session. The signing key and anisette identity stay, so signing in
    again needs no new certificate."""
    email = _clean(email)
    with _lock:
        migrate()
        order, chosen = _read()
        try:
            os.remove(os.path.join(folder(email), "account.plist"))
        except FileNotFoundError:
            pass
        order = [e for e in order if e != email]
        _write(order, (order[0] if order else "") if chosen == email else chosen)


def _move(name, into):
    try:
        os.makedirs(into, mode=0o700, exist_ok=True)
        os.replace(state.path(name), os.path.join(into, name))
    except FileNotFoundError:
        pass


def adopt_anisette(email):
    """The identity an altpair with one Apple ID left behind after signing out goes to
    the first Apple ID that signs in, so Apple doesn't see a new device."""
    with _lock:
        if is_guest(email) or emails():
            return
        names = [os.path.basename(p) for p in glob.glob(state.path("anisette-*.plist"))] + ["anisette-server"]
        for name in names:
            _move(name, folder(email))


def _stamp_apps(email):
    """The apps installed while there was one Apple ID are its own, unless they were
    signed for another team."""
    try:
        apps = json.loads(state.read_text("installed.json") or "[]")
        team = json.loads(state.read_text("teams.json") or "{}").get(_key(email), {}).get("id", "")
    except (ValueError, AttributeError):
        return
    if not isinstance(apps, list) or not apps:
        return
    for app in apps:
        if isinstance(app, dict) and not app.get("apple_id") and not app.get("signer") \
                and (not team or app.get("team") == team):
            app["apple_id"] = email
    state.write_private(state.path("installed.json"), json.dumps(apps, indent=2))


def migrate():
    """Moves the one Apple ID altpair 3.3.0 and earlier kept into its own folder."""
    old = state.path("account.plist")
    if not os.path.isfile(old):
        return
    with _lock:
        try:
            with open(old, "rb") as f:
                email = _clean(plistlib.load(f)["email"])
        except Exception:
            return
        if not email:
            return
        into = folder(email)
        names = [os.path.basename(p) for p in glob.glob(state.path("anisette-*.plist"))]
        for name in names + ["anisette-server", "signing-key.der"]:
            _move(name, into)
        _stamp_apps(email)
        order = _read()[0]
        if email not in order:
            order.append(email)
        _write(order, email)
        # Last: until it has moved, an interrupted move is taken up again.
        _move("account.plist", into)
