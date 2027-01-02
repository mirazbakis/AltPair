# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""App sources in AltStore's format: adding them, their apps and updates."""

import hashlib
import json
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlsplit

from . import ashell, state
from .log import line as log

LARGEST = 64 << 20
SHOWN = 60
_read = {}          # link: {"name", "apps"}
_errors = {}
_lock = threading.Lock()


class SourceError(Exception):
    pass


def links():
    saved = state.settings().get("sources")
    return [u for u in saved if isinstance(u, str)] if isinstance(saved, list) else []


def normal(text):
    """An https link from what was pasted, also from an altstore:// source link."""
    text = (text or "").strip()
    parts = urlsplit(text)
    if parts.scheme.lower() in ("altstore", "sidestore", "altload"):
        text = (parse_qs(parts.query).get("url") or [""])[0].strip()
    if "://" not in text:
        text = "https://" + text
    parts = urlsplit(text)
    if parts.scheme.lower() != "https" or not parts.hostname or "." not in parts.hostname or len(text) > 2048:
        raise SourceError("Paste a source link that starts with https://.")
    return text


def _same(a, b):
    return a.rstrip("/").lower() == b.rstrip("/").lower()


def parse(data):
    """{"name", "apps": [{bundle_id, name, developer, about, versions}]}"""
    try:
        raw = json.loads(data)
        listed = raw["apps"]
        if not isinstance(listed, list):
            raise ValueError
    except (ValueError, KeyError, TypeError) as e:
        raise SourceError("That link doesn't lead to a source altpair can read.") from e
    text = lambda d, k: d.get(k) if isinstance(d.get(k), str) else ""
    apps = []
    for a in listed:
        if not isinstance(a, dict) or not text(a, "bundleIdentifier"):
            continue
        versions = []
        for v in a.get("versions") if isinstance(a.get("versions"), list) and a.get("versions") else [a]:
            if isinstance(v, dict) and text(v, "version") and text(v, "downloadURL").startswith("https://"):
                versions.append({"version": text(v, "version"), "url": text(v, "downloadURL"),
                                 "sha256": text(v, "sha256"), "date": (text(v, "date") or text(v, "versionDate"))[:10],
                                 "min_ios": text(v, "minOSVersion"), "max_ios": text(v, "maxOSVersion"),
                                 "size": v.get("size") if isinstance(v.get("size"), int) else 0,
                                 "notes": (text(v, "localizedDescription") if v is not a else "")[:1500]})
        if versions:
            apps.append({"bundle_id": text(a, "bundleIdentifier"), "name": text(a, "name") or text(a, "bundleIdentifier"),
                         "developer": text(a, "developerName"), "about": text(a, "localizedDescription")[:3000],
                         "shots": _shots(a), "versions": versions[:30]})
    return {"name": text(raw, "name") or "Source", "apps": apps, "news": _news(raw.get("news"))}


def _news(listed):
    out = []
    for n in listed if isinstance(listed, list) else []:
        text = lambda k: n.get(k) if isinstance(n.get(k), str) else ""
        if isinstance(n, dict) and text("title"):
            out.append({"title": text("title")[:200], "caption": text("caption")[:1000], "date": text("date")[:10],
                        "url": text("url") if text("url").startswith("https://") else ""})
    return out[:50]


def news(own):
    """The news of every source and AltLoad's own, newest first."""
    with _lock:
        read = [_read[u] for u in links() if u in _read]
        has = any(_same(u, own) for u in links())
    if not has:
        try:
            read.append(_fetch(own))
        except Exception as e:
            log("news: %s" % e)
    found = [dict(n, source=s["name"]) for s in read for n in s.get("news", ())]
    return sorted(found, key=lambda n: n["date"], reverse=True)[:60]


def add_file(data):
    """A source from a .json file. Nothing is fetched for it again."""
    found = parse(data)
    link = "file:" + hashlib.sha256(data).hexdigest()[:24]
    state.write_private(_copy(link), data)
    with _lock:
        _read[link], _errors[link] = found, ""
    if link not in links():
        state.update_settings({"sources": links() + [link]})


def _shots(app):
    """The https addresses of an app's screenshots, in either way sources list them."""
    listed = app.get("screenshots") or app.get("screenshotURLs") or []
    if isinstance(listed, dict):
        listed = listed.get("iphone") or []
    found = [s.get("imageURL") if isinstance(s, dict) else s for s in listed] if isinstance(listed, list) else []
    return [s for s in found if isinstance(s, str) and s.startswith("https://") and len(s) <= 2048][:10]


def runs(version):
    """Whether this iPhone's iOS takes a version."""
    ios = ashell.ios_version()
    return not ios or not ((version["min_ios"] and newer(version["min_ios"], ios))
                           or (version["max_ios"] and newer(ios, version["max_ios"])
                               and not ios.startswith(version["max_ios"] + ".")))


def best(app):
    """The newest version that runs here, else the newest."""
    return next((v for v in app["versions"] if runs(v)), app["versions"][0])


def details(link, bundle_id):
    """An app's own page."""
    app = find(link, bundle_id)
    if app is None:
        raise SourceError("That app isn't in the source any more.")
    chosen = best(app)
    return {"link": link, "bundle_id": bundle_id, "name": app["name"], "developer": app["developer"],
            "about": app["about"], "notes": chosen["notes"], "version": chosen["version"], "shots": len(app["shots"]),
            "size": chosen["size"], "versions": [{"version": v["version"], "date": v["date"], "min_ios": v["min_ios"],
                                                  "max_ios": v["max_ios"], "runs": runs(v)} for v in app["versions"]]}


def screenshot(link, bundle_id, number):
    """(type, bytes) of a screenshot, fetched here so the page itself asks nobody but altpair."""
    from .catalog import client
    app = find(link, bundle_id)
    if app is None or not 0 <= number < len(app["shots"]):
        return None
    r = client().get(app["shots"][number], timeout=20)
    data = r.read()
    if not r.ok or len(data) > 12 << 20:
        return None
    kinds = ((b"\x89PNG", "image/png"), (b"\xff\xd8\xff", "image/jpeg"), (b"RIFF", "image/webp"))
    return next(((kind, data) for start, kind in kinds if data.startswith(start)), None)


def _copy(link):
    return os.path.join(state.path("sources"), hashlib.sha256(link.encode()).hexdigest()[:24] + ".json")


def _fetch(link):
    if link.startswith("file:"):
        with open(_copy(link), "rb") as f:
            return parse(f.read())
    from .catalog import client
    r = client().get(link, headers={"Accept": "application/json"}, timeout=25)
    data = r.read()
    if not r.ok:
        raise SourceError("The source answered HTTP %d." % r.status)
    if len(data) > LARGEST:
        raise SourceError("That source is too large.")
    found = parse(data)
    state.write_private(_copy(link), data)
    return found


def load(link):
    """Reads a source again. One that is down keeps the apps it had."""
    try:
        found, error = _fetch(link), ""
    except Exception as e:
        log("sources: %s: %s" % (urlsplit(link).hostname, e))
        found, error = None, str(e) or "The source doesn't answer."
        try:
            with open(_copy(link), "rb") as f:
                found = parse(f.read())
        except (OSError, SourceError):
            pass
    with _lock:
        if found is not None:
            _read[link] = found
        _errors[link] = error
    return found


def load_all(again=True):
    wanted = [u for u in links() if again or u not in _read]
    if wanted:
        with ThreadPoolExecutor(min(len(wanted), 6)) as pool:
            list(pool.map(load, wanted))


def add(text):
    link = normal(text)
    have = links()
    if any(_same(link, u) for u in have):
        raise SourceError("That source is already added.")
    found = _fetch(link)
    with _lock:
        _read[link], _errors[link] = found, ""
    state.update_settings({"sources": have + [link]})
    return found["name"]


def remove(link):
    state.update_settings({"sources": [u for u in links() if u != link]})
    with _lock:
        _read.pop(link, None)
        _errors.pop(link, None)
    try:
        os.remove(_copy(link))
    except OSError:
        pass


def newer(a, b):
    """Whether version a comes after b, number by number."""
    def numbers(v):
        found = [int(n) for n in re.findall(r"\d+", v)[:8]]
        while found and not found[-1]:
            found.pop()
        return found
    return bool(numbers(a)) and bool(numbers(b)) and numbers(a) > numbers(b)


def overview():
    with _lock:
        return [{"link": u, "name": _read[u]["name"] if u in _read else urlsplit(u).hostname,
                 "count": len(_read[u]["apps"]) if u in _read else 0, "error": _errors.get(u, "")} for u in links()]


def search(link, words):
    """The apps of a source (of all when `link` is empty) with `words` in them."""
    words = (words or "").lower().split()
    out, more = [], False
    with _lock:
        read = [(u, _read[u]) for u in links() if u in _read and (not link or u == link)]
    for u, source in read:
        for a in source["apps"]:
            if all(w in (a["name"] + " " + a["developer"] + " " + a["bundle_id"]).lower() for w in words):
                if len(out) == SHOWN:
                    return {"apps": out, "more": True}
                out.append({"link": u, "bundle_id": a["bundle_id"], "name": a["name"], "developer": a["developer"],
                            "version": best(a)["version"]})
    return {"apps": out, "more": more}


def find(link, bundle_id):
    with _lock:
        source = _read.get(link)
    return next((a for a in source["apps"] if a["bundle_id"] == bundle_id), None) if source else None


def updates(entries):
    """{bundle ID as installed: the newer version} of apps that came from a source."""
    skipped = state.settings().get("skipped_updates")
    skipped = skipped if isinstance(skipped, dict) else {}
    out = {}
    for e in entries:
        app = find(e.origin, e.original_id) if e.origin else None
        version = best(app) if app else None
        if app and runs(version) and newer(version["version"], e.version) and \
                skipped.get(e.bundle_id) != version["version"]:
            out[e.bundle_id] = version["version"]
    return out


def skip(bundle_id, version):
    skipped = state.settings().get("skipped_updates")
    skipped = dict(skipped) if isinstance(skipped, dict) else {}
    skipped[bundle_id] = version
    state.update_settings({"skipped_updates": skipped})
