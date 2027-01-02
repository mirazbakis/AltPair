# altpair. Copyright (C) 2027 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Commands for Shortcuts and the terminal. They go through altpair's own local
server: the one that is open, or one started here for as long as it takes."""

import json
import os
import sys
import threading
import time
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

from . import location, state, tunnel, web


class CommandError(Exception):
    pass


class Client:
    """Does what the page does, over the same address."""

    def __init__(self, url, token_header=web.TOKEN_HEADER):
        self.url = url
        self.headers = {token_header: urlsplit(url).path.strip("/").split("/")[0]}

    def _get(self, what):
        with urlopen(Request(self.url + what, headers=self.headers), timeout=20) as r:
            return json.load(r)

    def state(self):
        return self._get("state")

    def items(self, name):
        found = self._get("lists").get(name) or {}
        return found.get("items"), found.get("error"), found.get("at", 0), found.get("loading")

    def act(self, action, **more):
        before = self.state().get("notice") or {}
        data = json.dumps(dict(more, action=action)).encode()
        urlopen(Request(self.url + "action", data=data, headers=dict(self.headers, **{"Content-Type": "application/json"}),
                        method="POST"), timeout=20).close()
        said = self.state().get("notice") or {}
        if said.get("at") != before.get("at") and not said.get("ok"):
            raise CommandError(said["text"])
        return said.get("text", "") if said.get("at") != before.get("at") else ""

    def upload(self, kind, path):
        with open(path, "rb") as f:
            data = f.read()
        r = Request("%supload/%s/%s" % (self.url, kind, quote(os.path.basename(path))), data=data, headers=self.headers, method="POST")
        try:
            with urlopen(r, timeout=120) as answer:
                return json.load(answer)
        except OSError as e:
            raise CommandError(e.read().decode("utf-8", "replace") if hasattr(e, "read") else str(e)) from e

    def load(self, name, action, **more):
        """A list, once it has been asked for again."""
        at = self.items(name)[2]
        self.act(action, **more)
        end = time.monotonic() + 120
        while time.monotonic() < end:
            items, error, now, loading = self.items(name)
            if now != at and not loading:
                if error:
                    raise CommandError(error)
                return items
            time.sleep(0.1)
        raise CommandError("That took too long.")

    def job(self, action, **more):
        """Runs a job to its end; what it says."""
        self.act(action, **more)
        shown = ""
        while True:
            job = self.state()["job"]
            if job is None:
                return ""
            if job["done"]:
                self.act("job.dismiss")
                if not job["ok"]:
                    raise CommandError(job["result"])
                return job["result"]
            if job["question"]:
                self.act("job.answer", answer=self._answer(job["question"]))
                time.sleep(0.6)
            elif job["message"] != shown:
                shown = job["message"]
                print(shown, file=sys.stderr, flush=True)
            time.sleep(0.2)

    @staticmethod
    def _answer(question):
        print("%s: %s" % (question["title"], question["message"]), file=sys.stderr)
        for n, o in enumerate(question["options"], 1):
            print("  %d. %s" % (n, o), file=sys.stderr)
        try:
            return question["options"][int(input("Choose a number: ").strip()) - 1]
        except (ValueError, IndexError, EOFError):
            return "Cancel"


def add_arguments(parser):
    add = parser.add_argument
    add("--refresh-app", metavar="ID", help="refresh one app")
    add("--apps", action="store_true", help="list your apps and the days they have left")
    add("--jit", metavar="ID", help="open an app with JIT")
    add("--location", metavar="PLACE", help="set the location: a saved place, an address, or 45.46,9.19")
    add("--reset-location", action="store_true", help="use the real location again")
    add("--current-location", action="store_true", help="say where the location is set")
    add("--places", action="store_true", help="list the saved places")
    add("--save-place", nargs=2, metavar=("NAME", "PLACE"), help="save a place")
    add("--remove-place", metavar="NAME", help="remove a saved place")
    add("--route", metavar="FILE", help="play a route file")
    add("--travel", metavar="PLACE", help="go to a place along the roads")
    add("--stop-route", action="store_true", help="stop a route where it is")
    add("--speed", type=float, metavar="KMH", help="speed for --route and --travel")
    add("--on-foot", action="store_true", help="plan --travel on foot")
    add("--pairing-file", action="store_true", help="save this iPhone's pairing file")
    add("--import-pairing", metavar="FILE", help="import a pairing file")
    add("--add-source", metavar="LINK", help="add a source")
    add("--anisette-servers", action="store_true", help="check the anisette servers")
    add("--developer-mode", action="store_true", help="say whether Developer Mode is on")
    add("--log", action="store_true", help="print altpair's log")


NAMES = ("refresh_app", "apps", "jit", "location", "reset_location", "current_location", "places", "save_place",
         "remove_place", "route", "travel", "stop_route", "pairing_file", "import_pairing", "add_source",
         "anisette_servers", "developer_mode", "log")


def wanted(args):
    return [n for n in NAMES if getattr(args, n)]


def _app(client, text):
    """An installed app by its bundle ID, the one it was published with, or its name."""
    low = text.lower()
    apps = client.state()["apps"]
    for key in ("bundle_id", "original_id", "name"):
        found = next((a for a in apps if a[key].lower() == low), None)
        if found:
            return found["bundle_id"]
    return text


def _place(text):
    from . import maps
    try:
        return location.find(text)
    except (location.LocationError, maps.MapError) as e:
        raise CommandError(str(e)) from e


def run(client, name, args):
    """One command; its answer in a line."""
    given = getattr(args, name)
    if name == "log":
        return state.read_text("altpair.log")[-20000:].rstrip() or "The log is empty."
    if name == "apps":
        left = lambda a: max(0, int((a["expires"] - time.time()) // 86400)) if a["expires"] else None
        lines = ["%s: %s" % (a["name"], "deactivated" if a["deactivated"] else "%d days left" % left(a) if a["expires"] else "?")
                 for a in sorted(client.state()["apps"], key=lambda a: a["expires"] or 1 << 60)]
        return "\n".join(lines) or "No apps yet."
    if name == "refresh_app":
        return client.job("apps.refresh", bundle_id=_app(client, given))
    if name == "jit":
        bundle_id = _app(client, given)
        if not any(a["bundle_id"] == bundle_id for a in client.state()["apps"]):
            client.load("jit", "jit.list")
        return client.job("jit.open", bundle_id=bundle_id, folder="")
    if name == "location":
        shown, place = _place(given)
        client.job("location.simulate", lat=place[0], lon=place[1])
        return "The location is set to %s." % shown
    if name == "reset_location":
        client.act("location.stop")
        return "Using the real location."
    if name == "current_location":
        now = client.state()["location"]
        return "%.5f, %.5f" % (now["lat"], now["lon"]) if now["on"] else "Using the real location."
    if name == "places":
        return "\n".join("%s: %.5f, %.5f" % (p["name"], p["lat"], p["lon"]) for p in location.places()) or "No saved places."
    if name == "save_place":
        _, place = _place(given[1])
        client.act("place.save", name=given[0], lat=place[0], lon=place[1])
        return "%s is saved." % given[0]
    if name == "remove_place":
        found = next((p for p in location.places() if p["name"].casefold() == given.casefold()), None)
        if found is None:
            raise CommandError("There's no saved place called %s." % given)
        client.act("place.remove", id=found["id"])
        return "%s is removed." % found["name"]
    if name == "stop_route":
        client.act("location.stop-driving")
        return "The route stopped."
    if name in ("route", "travel"):
        if name == "route":
            client.upload("route", given)
        else:
            shown, place = _place(given)
            now = client.state()["location"]
            if not now["on"]:
                raise CommandError("Set a location first: the route starts there.")
            client.load("route", "location.plan", stops=[[now["lat"], now["lon"]], list(place)], on_foot=args.on_foot)
        on_foot = args.on_foot or name == "route"
        client.job("location.drive", speed=args.speed or (5 if on_foot else 50), end="stay")
        return "On the way."
    if name == "pairing_file":
        return client.act("pairing.export")
    if name == "import_pairing":
        return client.act("pairing.import", file=client.upload("pairing", given)["file"])
    if name == "add_source":
        client.load("sources", "source.add", link=given)
        return "The source is added."
    if name == "anisette_servers":
        return "\n".join("%s: %s" % (s["name"], "%d ms" % s["ms"] if s["ms"] is not None else "no answer")
                         for s in client.load("anisette-status", "anisette.check"))
    client.load("health", "health.check")
    on = next((h["good"] for h in client.items("health")[0] if h["name"] == "Developer Mode"), None)
    return {True: "On", False: "Off"}.get(on, "altpair can't tell: check pairing and the VPN.")


def _stay(client):
    """A location or a JIT session lasts only while altpair runs."""
    while True:
        now = client.state()
        if not now["location"]["on"] and not now["jit"]:
            return
        time.sleep(1)


def main(names, args):
    if names == ["log"]:
        print(run(None, "log", args))
        return 0
    instance = web.claim_server_instance()
    server = controller = None
    stop, workers = threading.Event(), []
    try:
        if instance.owned:
            from .controller import PairingController
            page = web.PageState()
            controller = PairingController(page)
            server, _ = web.start_server(state=page, on_action=controller)
            instance.publish(server.url)
            workers = tunnel.serve_tunnels(stop, page.set_tunnel_port)
            client = Client(server.url)
        elif instance.existing_url:
            client = Client(instance.existing_url)
        else:
            raise CommandError("altpair is already starting. Try again in a moment.")
        for name in names:
            print(run(client, name, args), flush=True)
        if instance.owned:
            _stay(client)
        return 0
    except (CommandError, OSError) as e:
        print("altpair: %s" % e, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        stop.set()
        if controller is not None:
            controller.close()
        if server is not None:
            server.shutdown()
            server.server_close()
        for worker in workers:
            worker.join(timeout=2)
        instance.close()
