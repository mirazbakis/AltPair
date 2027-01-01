# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""The apps altpair installs, where each one's newest build is found, and
the download (kept in ~/Documents/.altpair/ipas, resumed after a break)."""

import hashlib
import os
import threading

from . import __version__, http, state
from .log import line as log

ALTLOAD_GITHUB = "https://github.com/mirazbakis/AltLoad/releases/latest/download/AltLoad.ipa"
ALTLOAD_MIRROR = "https://altload.org/altpair/AltLoad.ipa"


def _source(url):
    return ("source", url)


def _github(repo, asset):
    return ("github", repo, asset)


def _nightly(repo, tag, asset):
    return ("nightly", repo, tag, asset)


def _releases(api, prefix):
    return ("releases", api, prefix)


def _pinned(version, url):
    return ("pinned", version, url)


# key, name, one line about it, bundle ID, feeds in order (the last is a fixed build).
APPS = [
    {"key": "altload", "name": "AltLoad", "about": "Sideload, refresh and JIT on this iPhone",
     "bundle_id": "com.mirazbakis.AltLoad",
     "feeds": [("altload-api",), _pinned("latest", ALTLOAD_GITHUB), _pinned("latest", ALTLOAD_MIRROR)]},
    {"key": "altstore", "name": "AltStore", "about": "The original alternative app store",
     "bundle_id": "com.rileytestut.AltStore",
     "feeds": [_source("https://apps.altstore.io"), _source("https://cdn.altstore.io/file/altstore/apps.json"),
               _pinned("2.3.4", "https://cdn.altstore.io/file/altstore/apps/altstore/2_3_4.ipa")]},
    {"key": "altstore-beta", "name": "AltStore Beta", "about": "Early builds of AltStore's next version",
     "bundle_id": "com.rileytestut.AltStore.Beta",
     "feeds": [_source("https://apps.altstore.io"), _source("https://cdn.altstore.io/file/altstore/apps.json"),
               _pinned("2.3.4b", "https://cdn.altstore.io/file/altstore/apps/altstore/2_3_4_b.ipa")]},
    {"key": "sidestore", "name": "SideStore", "about": "Refreshes apps itself, no computer needed",
     "bundle_id": "com.SideStore.SideStore",
     "feeds": [_source("https://apps.sidestore.io"), _source("https://sidestore.io/apps.json"),
               _github("SideStore/SideStore", "SideStore.ipa"),
               _pinned("0.6.2", "https://github.com/SideStore/SideStore/releases/download/0.6.2/SideStore.ipa")]},
    {"key": "sidestore-nightly", "name": "SideStore Nightly", "about": "Newest SideStore build",
     "bundle_id": "com.SideStore.SideStore",
     "feeds": [_nightly("SideStore/SideStore", "nightly", "SideStore.ipa"),
               _pinned("Nightly", "https://github.com/SideStore/SideStore/releases/download/nightly/SideStore.ipa")]},
    {"key": "livecontainer", "name": "LiveContainer + SideStore", "about": "Run apps without installing them",
     "bundle_id": "com.kdt.livecontainer",
     "feeds": [_github("LiveContainer/LiveContainer", "LiveContainer+SideStore.ipa"),
               _pinned("3.8.0", "https://github.com/LiveContainer/LiveContainer/releases/download/3.8.0/"
                                "LiveContainer%2BSideStore.ipa")]},
    {"key": "livecontainer-nightly", "name": "LiveContainer + SideStore Nightly",
     "about": "Newest LiveContainer + SideStore build", "bundle_id": "com.kdt.livecontainer",
     "feeds": [_nightly("LiveContainer/LiveContainer", "nightly", "LiveContainer+SideStore.ipa"),
               _pinned("Nightly", "https://github.com/LiveContainer/LiveContainer/releases/download/nightly/"
                                  "LiveContainer%2BSideStore.ipa")]},
    {"key": "livecontainer2", "name": "LiveContainer 2", "about": "A second one, which shares its apps",
     "bundle_id": "com.kdt.LiveContainer2", "copy": "LiveContainer2", "feeds": []},
    {"key": "livecontainer3", "name": "LiveContainer 3", "about": "A third one, which shares its apps",
     "bundle_id": "com.kdt.LiveContainer3", "copy": "LiveContainer3", "feeds": []},
    {"key": "husk", "name": "Husk", "about": "Android apps and games", "bundle_id": "com.husk.app",
     "feeds": [_source("https://raw.githubusercontent.com/Leviidev/Husk/main/altsource.json"),
               _github("Leviidev/Husk", "Husk.ipa"),
               _pinned("3.3", "https://github.com/Leviidev/Husk/releases/download/3.3/Husk.ipa")]},
    {"key": "utm", "name": "UTM", "about": "Virtual machines", "bundle_id": "com.utmapp.UTM",
     "feeds": [_github("utmapp/UTM", "UTM.ipa"),
               _pinned("5.0.8", "https://github.com/utmapp/UTM/releases/download/v5.0.8/UTM.ipa")]},
    {"key": "melonx", "name": "MeloNX", "about": "Nintendo Switch emulator", "bundle_id": "com.stossy11.MeloNX",
     "feeds": [_releases("https://starforgejo.dev/api/v1/repos/projects/MeloNX/releases/latest", "MeloNX"),
               _pinned("2.7", "https://starforgejo.dev/projects/MeloNX/releases/download/2.7/MeloNX.ipa")]},
    {"key": "madeira", "name": "Madeira", "about": "Windows PC games", "bundle_id": "com.madeira.emulator",
     "feeds": [_releases("https://api.github.com/repos/willfaust/Madeira/releases/latest", "Madeira"),
               _pinned("0.2.0", "https://github.com/willfaust/Madeira/releases/download/v0.2.0/Madeira-0.2.0.ipa")]},
]


for _copy in [a for a in APPS if a.get("copy")]:
    _copy["feeds"] = next(a["feeds"] for a in APPS if a["key"] == "livecontainer")


def find(key):
    key = (key or "").strip().lower()
    return next((a for a in APPS if a["key"] == key), None)


def listing():
    """What the page shows: no feeds."""
    return [{"key": a["key"], "name": a["name"], "about": a["about"]} for a in APPS]


_client = None
_client_lock = threading.Lock()


def client():
    global _client
    with _client_lock:
        if _client is None:
            _client = http.Client(timeout=30, user_agent="altpair/" + __version__)
        return _client


def _json(url):
    r = client().get(url, headers={"Accept": "application/json"}, timeout=20)
    if not r.ok:
        r.read()
        raise RuntimeError("HTTP %d" % r.status)
    return r.json()


def from_source(source, bundle_id):
    apps = source.get("apps") if isinstance(source, dict) else None
    app = next((a for a in apps or [] if isinstance(a, dict) and a.get("bundleIdentifier") == bundle_id), None)
    if app is None:
        return None
    versions = app.get("versions")
    v = versions[0] if isinstance(versions, list) and versions and isinstance(versions[0], dict) else app
    version, url = v.get("version"), v.get("downloadURL")
    if isinstance(version, str) and isinstance(url, str) and url.startswith("https://"):
        sha = v.get("sha256") if isinstance(v.get("sha256"), str) else ""
        return {"version": version, "url": url, "sha256": sha}
    return None


def from_release(release, matches):
    tag = release.get("tag_name") if isinstance(release, dict) else None
    for asset in (release or {}).get("assets") or []:
        name, url = asset.get("name"), asset.get("browser_download_url")
        if isinstance(name, str) and isinstance(url, str) and matches(name):
            version = tag.lstrip("v") if isinstance(tag, str) else "latest"
            return {"version": version, "url": url, "sha256": ""}
    return None


def from_nightly(release, asset_name):
    for asset in (release or {}).get("assets") or []:
        if asset.get("name") == asset_name and isinstance(asset.get("browser_download_url"), str):
            day = str(asset.get("updated_at") or "")[:10]
            return {"version": ("Nightly " + day).strip(), "url": asset["browser_download_url"], "sha256": ""}
    return None


def _from_feed(app, feed):
    kind = feed[0]
    if kind == "source":
        return from_source(_json(feed[1]), app["bundle_id"])
    if kind == "github":
        return from_release(_json("https://api.github.com/repos/%s/releases/latest" % feed[1]),
                            lambda n: n == feed[2])
    if kind == "nightly":
        return from_nightly(_json("https://api.github.com/repos/%s/releases/tags/%s" % (feed[1], feed[2])), feed[3])
    if kind == "releases":
        return from_release(_json(feed[1]), lambda n: n.startswith(feed[2]) and n.endswith(".ipa"))
    if kind == "altload-api":
        return from_release(_json("https://api.github.com/repos/mirazbakis/AltLoad/releases/latest"),
                            lambda n: n == "AltLoad.ipa")
    if kind == "pinned":
        r = client().head(feed[2], timeout=10)
        r.read()
        if not 200 <= r.status < 400:
            raise RuntimeError("HTTP %d" % r.status)
        return {"version": feed[1], "url": feed[2], "sha256": ""}
    return None


def latest(app):
    """The newest build of `app` from the first feed that answers."""
    first_error = None
    for feed in app["feeds"]:
        try:
            found = _from_feed(app, feed)
            if found:
                return found
        except Exception as e:
            log("catalog: %s: %s" % (app["key"], e))
            first_error = first_error or str(e)
    raise RuntimeError("Couldn't find %s's newest build (%s). Its site may be down. Try again later."
                       % (app["name"], first_error or "nothing listed"))


def cache_path(key, release):
    name = hashlib.sha256(("%s|%s|%s" % (key, release["url"], release["version"])).encode()).hexdigest()[:24]
    return os.path.join(state.path("ipas"), "%s-%s.ipa" % (key, name))


def whole_zip(path):
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            if f.read(2) != b"PK":
                return False
            f.seek(max(size - 65558, 0))
            tail = f.read()
    except OSError:
        return False
    return tail.rfind(b"PK\x05\x06") >= 0


def download(key, release, progress):
    """Downloads into ipas/, reusing a whole earlier copy, and going on from
    where a broken download stopped (HTTP Range)."""
    os.makedirs(state.path("ipas"), exist_ok=True)
    path = cache_path(key, release)
    if os.path.exists(path) and whole_zip(path):
        return path
    partial = path[:-4] + ".part"
    have = os.path.getsize(partial) if os.path.exists(partial) else 0
    headers = {"Range": "bytes=%d-" % have} if have else {}
    try:
        r = client().get(release["url"], headers=headers, timeout=1800)
    except http.HttpError as e:
        raise RuntimeError("The download failed: %s" % e) from e
    if r.status == 416:
        r.read()
        have, r = 0, client().get(release["url"], timeout=1800)
    if not r.ok:
        r.read()
        raise RuntimeError("The download failed: HTTP %d" % r.status)
    if r.status != 206:
        have = 0
    length = r.content_length()
    total = have + length if length is not None else 0
    done = have
    with open(partial, "ab" if have else "wb", buffering=1 << 20) as f:
        while True:
            try:
                piece = r.chunk()
            except http.HttpError as e:
                raise RuntimeError("The download broke off. Try again: it goes on from where it stopped.") from e
            if not piece:
                break
            f.write(piece)
            done += len(piece)
            progress(done, total)
    if length is not None and done != total:
        raise RuntimeError("The download stopped early. Try again: it goes on from where it stopped.")
    if release.get("sha256"):
        h = hashlib.sha256()
        with open(partial, "rb") as f:
            for piece in iter(lambda: f.read(1 << 20), b""):
                h.update(piece)
        if h.hexdigest() != release["sha256"].lower():
            os.remove(partial)
            raise RuntimeError("The download doesn't match its published checksum.")
    if not whole_zip(partial):
        os.remove(partial)
        raise RuntimeError("The download isn't a whole IPA.")
    os.replace(partial, path)
    for name in os.listdir(state.path("ipas")):
        other = os.path.join(state.path("ipas"), name)
        if name.startswith(key + "-") and other != path and name.endswith(".ipa"):
            try:
                os.remove(other)
            except OSError:
                pass
    return path

