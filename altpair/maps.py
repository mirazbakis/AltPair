# altpair. Copyright (C) 2027 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""The free servers behind Tools › Location. altpair asks them itself, so the
page talks to nobody else: map pictures from OpenStreetMap (kept for a month,
two at a time), places from Photon (only when Search is tapped), and routes from
FOSSGIS's OSRM (one request a second)."""

import os
import threading
import time
from urllib.parse import urlencode

from . import http, routes, state

TILES = "https://tile.openstreetmap.org/%d/%d/%d.png"
SEARCH = "https://photon.komoot.io/api/?"
ROUTE = "https://routing.openstreetmap.de/routed-%s/route/v1/driving/%s?overview=full&geometries=geojson"
KEPT, MOST = 30 * 86400, 600
_two = threading.Semaphore(2)
_turn = threading.Lock()
_last = 0.0


class MapError(Exception):
    pass


def _client():
    from .catalog import client
    return client()


def tile(z, x, y):
    """A map picture, or None."""
    if not (0 <= z <= 19 and 0 <= x < 1 << z and 0 <= y < 1 << z):
        return None
    folder = state.path("tiles")
    path = os.path.join(folder, "%d-%d-%d.png" % (z, x, y))
    kept = None
    try:
        with open(path, "rb") as f:
            kept = f.read()
        if time.time() - os.path.getmtime(path) < KEPT:
            return kept
    except OSError:
        pass
    with _two:
        try:
            r = _client().get(TILES % (z, x, y), timeout=15)
            data = r.read()
        except http.HttpError:
            return kept
    if not r.ok or not data.startswith(b"\x89PNG") or len(data) > 1 << 20:
        return kept
    try:
        os.makedirs(folder, mode=0o700, exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        _prune(folder)
    except OSError:
        pass
    return data


def _prune(folder):
    names = os.listdir(folder)
    if len(names) > MOST:
        paths = sorted((os.path.join(folder, n) for n in names), key=os.path.getmtime)
        for path in paths[:len(paths) - MOST + 100]:
            os.remove(path)


def _ask(url):
    """One question at a time, and a second between them."""
    global _last
    with _turn:
        time.sleep(max(0.0, 1.0 - (time.monotonic() - _last)))
        try:
            r = _client().get(url, timeout=20)
            return r.status, r.json()
        except (http.HttpError, ValueError) as e:
            raise MapError("The map server didn't answer. Try again later.") from e
        finally:
            _last = time.monotonic()


def search(words):
    """[{"name", "detail", "lat", "lon"}]"""
    words = " ".join(str(words).split())[:200]
    if not words:
        return []
    status, found = _ask(SEARCH + urlencode({"q": words, "limit": 10}))
    if status != 200 or not isinstance(found, dict):
        raise MapError("The search didn't work. Try again later.")
    out = []
    for f in found.get("features") or []:
        try:
            p, (lon, lat) = f["properties"], f["geometry"]["coordinates"][:2]
        except (KeyError, TypeError, ValueError):
            continue
        place = routes.point(lat, lon)
        if place is None:
            continue
        street = " ".join(str(p[k]) for k in ("street", "housenumber") if p.get(k))
        parts = list(dict.fromkeys(str(v) for v in (street, p.get("city"), p.get("state"), p.get("country")) if v))
        name = str(p.get("name") or (parts.pop(0) if parts else "Place"))
        out.append({"name": name[:120], "detail": ", ".join(x for x in parts if x != name)[:200],
                    "lat": place[0], "lon": place[1]})
    return out


def plan(stops, on_foot):
    """The points of a route along the roads through every stop."""
    where = ";".join("%.6f,%.6f" % (lon, lat) for lat, lon in stops)
    status, found = _ask(ROUTE % ("foot" if on_foot else "car", where))
    try:
        points = [routes.point(lat, lon) for lon, lat in found["routes"][0]["geometry"]["coordinates"]]
    except (KeyError, IndexError, TypeError, ValueError):
        points = []
    points = [p for p in points if p]
    if len(points) < 2:
        raise MapError("There's no route between those places." if status in (200, 400)
                       else "The route server didn't answer. Try again later.")
    return points
