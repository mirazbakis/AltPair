# altpair. Copyright (C) 2027 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Settings › Backup & Restore: altpair's settings in one file. Passwords,
sessions, keys and pairing files are never in it."""

import json
import time

from . import client_config, customize, install_ops, location, sources, state
from .device import jsjit

FORMAT = "altpair-backup"
LARGEST = 4 << 20
_text = lambda most: lambda v: isinstance(v, str) and len(v) <= most
_flag = lambda v: isinstance(v, bool)
_texts = lambda v: isinstance(v, list) and len(v) <= 100 and all(isinstance(x, str) and len(x) <= 2048 for x in v)
_map = lambda v: isinstance(v, dict) and len(v) <= 500 and all(
    isinstance(k, str) and isinstance(x, str) and len(k) + len(x) <= 600 for k, x in v.items())
SETTINGS = {
    "anisette": _text(2048), "anisette_servers": _texts, "client_config": _map, "sign_in_apps": _flag,
    "check_updates": _flag, "skipped_updates": _map, "jit_scripts": _map, "jit_pinned": _texts, "location_drift": _flag,
    "accent": _text(6), "sounds": _flag, "simple_icons": _flag, "open_after": _flag, "review": _flag, "pause_vpn": _flag,
    "capabilities": _texts, "certificate_name": _text(40),
}


class SettingsError(Exception):
    pass


def make():
    saved = state.settings()
    scripts = {s["name"]: jsjit.source(s["id"]) for s in jsjit.listed()}
    return json.dumps({
        "format": FORMAT, "version": 1, "date": int(time.time()),
        "settings": {k: saved[k] for k, fits in SETTINGS.items() if k in saved and fits(saved[k])},
        "sources": [u for u in sources.links() if u.startswith("https://")], "places": location.places(),
        "scripts": {k: v for k, v in scripts.items() if v},
        "apps": [dict(e.json(), ipa_path="", custom_icon="", lc_cert="") for e in install_ops.installed()
                 if not e.signer and not e.deactivated]}, indent=1)


def read(data):
    try:
        found = json.loads(data.decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError):
        found = None
    if not isinstance(found, dict) or found.get("format") != FORMAT:
        raise SettingsError("That isn't a backup altpair made.")
    return found


def restore(data):
    """Brings back what fits; what it says to tell the user."""
    found = read(data)
    given = found.get("settings") if isinstance(found.get("settings"), dict) else {}
    changes = {k: given[k] for k, fits in SETTINGS.items() if k in given and fits(given[k])}
    if "client_config" in changes:
        changes["client_config"] = client_config.parse(json.dumps(changes["client_config"]).encode()) \
            if changes["client_config"] else {}
    have = sources.links()
    links = [u for u in found.get("sources") or [] if isinstance(u, str) and u.startswith("https://") and u not in have]
    changes["sources"] = have + links[:100]
    state.update_settings(changes)
    here = {(p["name"], p["lat"], p["lon"]) for p in location.places()}
    places = 0
    for p in found.get("places") if isinstance(found.get("places"), list) else []:
        try:
            if (p["name"], p["lat"], p["lon"]) not in here:
                location.save_place(p["name"], p["lat"], p["lon"])
                places += 1
        except (KeyError, TypeError, AttributeError, location.LocationError):
            continue
    for name, text in (found.get("scripts") if isinstance(found.get("scripts"), dict) else {}).items():
        try:
            jsjit.add(name, text)
        except (ValueError, AttributeError, OSError):
            continue
    entries = install_ops.installed()
    ids, apps = {e.bundle_id for e in entries}, 0
    for a in found.get("apps") if isinstance(found.get("apps"), list) else []:
        if isinstance(a, dict) and isinstance(a.get("bundle_id"), str) and a["bundle_id"] and a["bundle_id"] not in ids:
            a = dict(a, ipa_path="", custom_icon="", lc_cert="", signer="", deactivated=False)
            options = a.get("options") if isinstance(a.get("options"), dict) else {}
            a["options"] = dict(options, tweaks=[], icon="", changes=customize.clean(options.get("changes")))
            entries.append(install_ops.Installed(**a))
            apps += 1
    install_ops.save_installed(entries)
    return "Restored: %d settings, %d sources, %d places and %d apps." % (len(changes) - 1, len(links), places, apps)
