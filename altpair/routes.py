# altpair. Copyright (C) 2027 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Routes for Tools › Location: reading a file, and where one is after a distance."""

import json
import math
import re
import xml.etree.ElementTree as ET

LARGEST = 8 << 20


class RouteError(Exception):
    pass


def point(latitude, longitude):
    """(latitude, longitude), or None when that is no place on Earth."""
    try:
        a, b = float(latitude), float(longitude)
    except (TypeError, ValueError):
        return None
    return (a, b) if math.isfinite(a) and math.isfinite(b) and abs(a) <= 90 and abs(b) <= 180 else None


def read(data):
    """The points of a GPX, KML, GeoJSON, JSON, CSV or text file."""
    for way in (_xml, _json, _text):
        found = way(data)
        if len(found) > 1:
            return found[:200000]
    raise RouteError("That file has no route altpair can read.")


def _xml(data):
    # No DTD: entities could grow without end.
    if b"<!DOCTYPE" in data[:4096].upper() or b"<!ENTITY" in data.upper():
        return []
    try:
        root = ET.fromstring(data)
    except (ET.ParseError, ValueError):
        return []
    found = {"trkpt": [], "rtept": [], "wpt": [], "line": []}
    for e in root.iter():
        name = str(e.tag).rsplit("}", 1)[-1]
        if name in found:
            found[name].append(point(e.get("lat"), e.get("lon")))
        elif name == "coord":
            parts = (e.text or "").split()
            found["line"].append(point(parts[1], parts[0]) if len(parts) > 1 else None)
        elif name == "coordinates":
            for group in (e.text or "").split():
                parts = group.split(",")
                found["line"].append(point(parts[1], parts[0]) if len(parts) > 1 else None)
    lists = [[p for p in found[k] if p] for k in ("trkpt", "rtept", "line", "wpt")]
    return next((points for points in lists if len(points) > 1), [])


def _json(data):
    try:
        return _collect(json.loads(data.decode("utf-8-sig")), 0)
    except (ValueError, UnicodeDecodeError, RecursionError):
        return []


def _pair(value):
    return isinstance(value, list) and len(value) >= 2 and \
        all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value[:2])


def _collect(value, depth, turned=False):
    """GeoJSON has the longitude first in its "coordinates"; the rest name them."""
    if depth > 12:
        return []
    if isinstance(value, dict):
        if "coordinates" in value:
            return _collect(value["coordinates"], depth + 1, True)
        named = lambda names: next((value[n] for n in names if n in value), None)
        found = point(named(("latitude", "lat")), named(("longitude", "lon", "lng", "long")))
        if found:
            return [found]
        for name in ("features", "geometry", "geometries", "points", "route", "locations", "track"):
            inner = _collect(value.get(name), depth + 1, turned)
            if inner:
                return inner
        return []
    if _pair(value):
        found = point(value[1], value[0]) if turned else point(value[0], value[1])
        return [found] if found else []
    return [p for v in value for p in _collect(v, depth + 1, turned)] if isinstance(value, list) else []


def _text(data):
    try:
        lines = data.decode("utf-8-sig").splitlines()
    except UnicodeDecodeError:
        return []
    out = []
    for line in lines:
        numbers = [w for w in re.split(r"[,;\s]+", line) if re.fullmatch(r"[+-]?\d+(\.\d+)?", w)]
        found = point(numbers[0], numbers[1]) if len(numbers) > 1 else None
        if found:
            out.append(found)
    return out


def distance(a, b):
    """Metres between two points."""
    p, q = math.radians(a[0]), math.radians(b[0])
    h = math.sin((q - p) / 2) ** 2 + math.cos(p) * math.cos(q) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2
    return 2 * 6371008.8 * math.asin(min(1, math.sqrt(h)))


class Route:
    def __init__(self, points):
        self.points = list(points)
        self.at = [0.0]
        for a, b in zip(self.points, self.points[1:]):
            self.at.append(self.at[-1] + distance(a, b))
        self.length = self.at[-1]

    def position(self, gone):
        """Where someone is after `gone` metres."""
        from bisect import bisect_right
        gone = max(0.0, min(gone, self.length))
        i = min(bisect_right(self.at, gone), len(self.points) - 1)
        a, b, step = self.points[i - 1], self.points[i], self.at[i] - self.at[i - 1]
        t = (gone - self.at[i - 1]) / step if step > 0 else 1.0
        return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t

    def drawn(self, most=600):
        """Few enough points for the page's map."""
        step = max(1, math.ceil(len(self.points) / most))
        return [[round(a, 6), round(b, 6)] for a, b in self.points[::step] + self.points[-1:]]
