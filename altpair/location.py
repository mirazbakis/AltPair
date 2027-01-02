# altpair. Copyright (C) 2027 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Tools › Location: this iPhone reports the chosen place until it is stopped.
iOS only keeps it while the connection is open and goes on being told, so a
thread holds a tunnel of its own, and silent audio keeps a-Shell running."""

import json
import math
import random
import secrets
import threading
import time

from . import awake, maps, routes, state
from .log import line as log

ENDS = ("stay", "again", "back", "stop")
AGAIN = 3.0         # the place is told again this often


class LocationError(Exception):
    pass


class Spoofer:
    def __init__(self):
        self.lock = threading.RLock()
        self.thread = None
        self._done, self._moved = threading.Event(), threading.Event()
        self.place = None           # where the pin was put, or how far a route got
        self.error = ""
        self.route = None
        self.speed, self.end = 5 / 3.6, "stay"
        self.driving = self.paused = False
        self.gone, self.forward = 0.0, True
        self.stops_at = None

    def running(self):
        return self.thread is not None and self.thread.is_alive() and not self._done.is_set()

    # --- what the page does ------------------------------------------------------------

    def start(self, link, place):
        """Begins at `place` on `link`, which this closes when it ends."""
        link.set(*place)
        with self.lock:
            self.place, self.error = place, ""
            self._done, self._moved = threading.Event(), threading.Event()
            self.thread = threading.Thread(target=self._hold, args=(link, self._done, self._moved), daemon=True,
                                           name="location")
            self.thread.start()

    def move(self, place):
        with self.lock:
            self.driving, self.place = False, place
        self._moved.set()

    def drive(self, speed, end):
        with self.lock:
            if self.route is None:
                raise LocationError("Open or plan a route first.")
            self.speed, self.end = max(0.3, min(speed, 300.0)), end if end in ENDS else "stay"
            self.gone, self.forward, self.paused, self.driving = 0.0, True, False, True
            self.place = self.route.points[0]
        self._moved.set()

    def pause(self, on):
        with self.lock:
            self.paused = bool(on) and self.driving

    def stop_driving(self):
        with self.lock:
            self.driving = self.paused = False

    def stop_after(self, minutes):
        with self.lock:
            self.stops_at = time.time() + minutes * 60 if minutes > 0 else None

    def stop(self, wait=0):
        with self.lock:
            self.driving = self.paused = False
            self.stops_at = None
            thread = self.thread
        self._done.set()
        self._moved.set()
        if wait and thread is not None:
            thread.join(wait)

    def use(self, points):
        with self.lock:
            self.driving = False
            self.route = routes.Route(points)

    def snapshot(self):
        with self.lock:
            on = self.running()
            return {"on": on, "lat": self.place[0] if on else None, "lon": self.place[1] if on else None,
                    "driving": on and self.driving, "paused": self.paused, "error": self.error,
                    "progress": min(1.0, self.gone / max(self.route.length, 1.0)) if self.route else 0,
                    "length": self.route.length if self.route else 0, "stops_at": self.stops_at if on else None,
                    "drift": state.settings().get("location_drift") is True}

    # --- the thread ---------------------------------------------------------------------

    def _step(self, seconds):
        """Moves along the route; False when the real location is wanted."""
        with self.lock:
            if self.stops_at is not None and time.time() >= self.stops_at:
                self.stops_at = None
                return False
            if not self.driving:
                return True
            length = self.route.length
            if not self.paused:
                self.gone += seconds * self.speed
            self.place = self.route.position(self.gone if self.forward else length - self.gone)
            if self.gone >= length:
                if self.end == "stop":
                    return False
                if self.end == "stay" or length < 1:
                    self.driving = False
                else:
                    self.gone = 0.0
                    self.forward = not self.forward if self.end == "back" else True
            return True

    def _told(self):
        """The place, or a spot a metre or two from it with Move a Little."""
        with self.lock:
            (lat, lon), still = self.place, not self.driving
        if still and state.settings().get("location_drift") is True:
            metres, angle = random.uniform(0, 2), random.uniform(0, 2 * math.pi)
            lat += metres * math.cos(angle) / 111320
            lon += metres * math.sin(angle) / (111320 * max(math.cos(math.radians(lat)), 0.01))
        return lat, lon

    def _hold(self, link, done, moved):
        release = awake.hold()
        last = time.monotonic()
        log("location: simulating")
        try:
            while not done.is_set():
                moved.wait(1.0 if self.driving else AGAIN)
                moved.clear()
                if done.is_set():
                    break
                now = time.monotonic()
                if not self._step(now - last):
                    break
                last = now
                link.set(*self._told())
            link.clear()
            log("location: back to the real one")
        except Exception as e:
            log("location: ended: %s" % e)
            with self.lock:
                self.error = "The connection ended, so iOS uses the real location again."
        finally:
            done.set()
            with self.lock:
                self.driving = self.paused = False
            try:
                link.close()
            except Exception:
                pass
            release()


# --- saved places --------------------------------------------------------------------

def places():
    try:
        found = json.loads(state.read_text("places.json") or "[]")
    except ValueError:
        found = []
    return [p for p in found if isinstance(p, dict) and isinstance(p.get("id"), str) and isinstance(p.get("name"), str)
            and routes.point(p.get("lat"), p.get("lon"))] if isinstance(found, list) else []


def _keep(listed):
    state.write_private(state.path("places.json"), json.dumps(listed[:200]))


def save_place(name, lat, lon):
    place = routes.point(lat, lon)
    if place is None:
        raise LocationError("That isn't a place on the map.")
    name = name.strip()[:60] or "%.4f, %.4f" % place
    _keep(places() + [{"id": secrets.token_hex(6), "name": name, "lat": place[0], "lon": place[1]}])


def rename_place(place_id, name):
    if name.strip():
        _keep([dict(p, name=name.strip()[:60]) if p["id"] == place_id else p for p in places()])


def remove_place(place_id):
    _keep([p for p in places() if p["id"] != place_id])


def find(text):
    """A saved place, coordinates, or the first thing the search finds: (name, place)."""
    text = text.strip()
    saved = next((p for p in places() if p["name"].casefold() == text.casefold()), None)
    if saved:
        return saved["name"], (saved["lat"], saved["lon"])
    parts = [p for p in text.replace(",", " ").split() if p]
    if len(parts) == 2 and routes.point(*parts):
        return text, routes.point(*parts)
    found = maps.search(text)
    if not found:
        raise LocationError("Nothing was found for %s." % text)
    return found[0]["name"], (found[0]["lat"], found[0]["lon"])
