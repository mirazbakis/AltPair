# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Pairing hold, timeouts, VPN checks, icons and the page's own content."""

import json
import os
import re
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "engine"))

import helpers  # noqa: E402,F401
from altpair import ashell, awake, controller, settings_icons, state  # noqa: E402
from altpair.page import PAGE  # noqa: E402
from altpair.pairing import announcer, flow  # noqa: E402
from altpair.vpn import CONNECTED, OFF, OTHER, VpnMonitor  # noqa: E402
from altpair.web import PageState, disk_state, start_server  # noqa: E402


def until(check, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.02)
    return False


class FakeFlow:
    Failed = flow.Failed

    def __init__(self, outcome):
        self.outcome = outcome
        self.go = threading.Event()

    def run(self, on_event, cancelled=None):
        on_event("waiting", None)
        self.go.wait(5)
        if self.outcome == "paired":
            on_event("paired", None)
        elif self.outcome == "failed":
            raise flow.Failed("no", "timeout")
        else:
            raise flow.Failed("cancelled", "cancelled")


class Hold(unittest.TestCase):
    def make(self, outcome):
        calls = {"held": 0, "released": 0}

        def hold():
            calls["held"] += 1
            return lambda: calls.__setitem__("released", calls["released"] + 1)

        with patch.object(awake, "hold", hold), patch("altpair.pairing.flow.adopt_legacy_pairing"), \
                patch("altpair.pairing.flow.load_record", return_value=None):
            c = controller.PairingController(PageState())
        c.flow = FakeFlow(outcome)
        return c, calls

    def test_held_from_start_until_each_end(self):
        for outcome in ("paired", "failed", "cancelled"):
            with self.subTest(outcome):
                c, calls = self.make(outcome)
                with patch.object(awake, "hold", lambda: (calls.__setitem__("held", calls["held"] + 1)
                                                          or (lambda: calls.__setitem__("released", calls["released"] + 1)))):
                    c("pair.start")
                    self.assertEqual((calls["held"], calls["released"]), (1, 0))
                    c.flow.go.set()
                    self.assertTrue(until(lambda: calls["released"] == 1))
                    until(lambda: c._thread is None)
                self.assertEqual(c.page_state.snapshot()["pairing"]["status"], outcome if outcome != "failed" else "failed")

    def test_more_than_six_starts(self):
        c, calls = self.make("cancelled")
        c.flow.go.set()
        with patch.object(awake, "hold", lambda: (lambda: None)):
            for _ in range(9):
                c("pair.start")
                self.assertTrue(until(lambda: c._thread is None))
                self.assertEqual(c.page_state.snapshot()["pairing"]["status"], "cancelled")

    def test_awake_waits_for_previous_thread(self):
        with patch.object(awake, "_keep", lambda done: done.wait(5)):
            first = awake.hold()
            thread = awake._thread
            first()
            second = awake.hold()
            self.assertFalse(thread.is_alive())
            second()


class Names(unittest.TestCase):
    def test_name_matches_page(self):
        self.assertEqual(flow.DISPLAY_NAME, "AltLoad")
        self.assertEqual(announcer.Announcer("/tmp").name, "AltLoad")
        self.assertIn("AltLoad", PAGE)
        self.assertNotIn("AltPair", flow.DISPLAY_NAME)


class AnnouncerFailures(unittest.TestCase):
    def test_damaged_live_json(self):
        for text in ("{", "[]", '{"service": 3}', "null"):
            with self.subTest(text), tempfile.TemporaryDirectory() as d:
                with open(os.path.join(d, "live.json"), "w") as f:
                    f.write(text)
                a = announcer.Announcer(d, net_info={})
                a.sweep()
                self.assertFalse(os.path.exists(os.path.join(d, "live.json")))

    def test_listen_failure_closes_ways(self):
        with tempfile.TemporaryDirectory() as d:
            a = announcer.Announcer(d, net_info={"ip": "192.0.2.5"})
            closed = []

            class W:
                sent = 0

                def close(self):
                    closed.append(1)

            with patch.object(announcer.ways, "Way", lambda net, wid: type("X", (W,), {"open": lambda s: None})()), \
                    patch.object(announcer.ways, "Net", lambda info: type("N", (), {"ip": "192.0.2.5"})()), \
                    patch.object(announcer, "listen", side_effect=OSError("busy")):
                self.assertFalse(a.start())
            self.assertEqual(a.state, "failed")
            self.assertTrue(closed)
            self.assertTrue(a.error)


class Timeout(unittest.TestCase):
    def test_wrong_code_times_out(self):
        class Ann:
            state = "wrong"
            tries = 1
            ways = []
            error = ""
            record = None

            def __init__(self, *a, on_state=None, **k):
                self.on_state = on_state

            def start(self):
                self.on_state("announcing", "")
                self.on_state("wrong", "")
                return True

            def stop(self):
                pass

        with patch.object(flow.announcer, "Announcer", Ann), patch.object(flow, "WAIT_FOR_DEVICE", 0.5):
            with self.assertRaises(flow.Failed) as e:
                flow.run(lambda *a: None)
        self.assertEqual(e.exception.reason, "timeout")


class OpenUrl(unittest.TestCase):
    def test_hidden_beacon_means_opened(self):
        with patch.object(ashell, "_run", return_value=""):
            self.assertTrue(ashell.open_url("x://", lambda: time.time() + 5))

    def test_no_beacon_means_not_opened(self):
        with patch.object(ashell, "_run", return_value=""), patch.object(ashell.time, "sleep", lambda s: None):
            self.assertFalse(ashell.open_url("x://", lambda: 0.0))


class Vpn(unittest.TestCase):
    def monitor(self, answers, found=None, **k):
        seen = []
        it = iter(answers)
        m = VpnMonitor(seen.append, probe=lambda w: next(it, False), discover=lambda: {"vpn": found}, **k)
        return m, seen

    def test_on(self):
        m, _ = self.monitor([True])
        self.assertEqual(m.check(), CONNECTED)

    def test_off(self):
        m, _ = self.monitor([])
        self.assertEqual(m.check(), OFF)

    def test_other_vpn(self):
        m, _ = self.monitor([], found={"iface": "utun3", "loopback": False})
        self.assertEqual(m.check(), OTHER)

    def test_flapping_needs_three_misses(self):
        m, _ = self.monitor([True])
        m.check()
        m.probe = lambda w: False
        self.assertEqual(m.check(), CONNECTED)
        self.assertEqual(m.check(), CONNECTED)
        self.assertEqual(m.check(), OFF)
        m.probe = lambda w: True
        self.assertEqual(m.check(), CONNECTED)

    def test_paused_while_busy_and_stops(self):
        calls = []
        m = VpnMonitor(lambda s: None, busy=lambda: True, probe=lambda w: calls.append(1) or True,
                       discover=lambda: {}, interval=0.05).start()
        time.sleep(0.2)
        m.stop()
        self.assertEqual(calls, [])
        self.assertFalse(m.thread.is_alive())


class Icons(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = patch.object(state, "home", return_value=self.tmp.name)
        p.start()
        self.addCleanup(p.stop)

    def run_icons(self, drawer):
        icons = settings_icons.SystemIcons(("vpn", "battery"), drawer, enabled=True)
        icons.start()
        icons.thread.join(5)
        return icons.snapshot()

    def test_png_becomes_data_uri(self):
        snap = self.run_icons(lambda n: b"\x89PNG" + n.encode())
        self.assertEqual(snap["state"], "ready")
        self.assertTrue(snap["icons"]["vpn"].startswith("data:image/png;base64,"))
        self.assertFalse(os.path.exists(settings_icons.marker_path()))

    def test_no_icon_means_fallback(self):
        self.assertEqual(self.run_icons(lambda n: None), {"state": "off", "icons": {}})

    def test_failing_draw_clears_marker(self):
        def boom(n):
            raise RuntimeError("x")
        self.assertEqual(self.run_icons(boom)["state"], "off")
        self.assertFalse(os.path.exists(settings_icons.marker_path()))

    def test_marker_left_behind_skips_drawing(self):
        os.makedirs(os.path.dirname(settings_icons.marker_path()), exist_ok=True)
        with open(settings_icons.marker_path(), "w") as f:
            f.write("drawing")
        drawn = []
        snap = self.run_icons(lambda n: drawn.append(n) or b"\x89PNG")
        self.assertEqual(snap["state"], "off")
        self.assertEqual(drawn, [])

    def test_disabled_off_ashell(self):
        self.assertEqual(settings_icons.SystemIcons(enabled=False).snapshot()["state"], "off")


class Routes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = patch.object(disk_state, "home", return_value=self.tmp.name)
        p.start()
        self.addCleanup(p.stop)
        self.state = PageState()
        self.server, _ = start_server(self.state)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.server.server_close)

    def call(self, path, token=True, body=None):
        headers = {"X-AltPair-Token": self.server.token} if token else {}
        data = json.dumps(body).encode() if body is not None else None
        if data:
            headers["Content-Type"] = "application/json"
        return urlopen(Request(self.server.url + path, data=data, headers=headers))

    def test_icons_and_visibility_need_token(self):
        for path, body in (("icons", None), ("visibility", {"hidden": True})):
            with self.subTest(path):
                with self.assertRaises(HTTPError) as e:
                    self.call(path, token=False, body=body)
                self.assertEqual(e.exception.code, 403)
                e.exception.close()

    def test_icons_served(self):
        with self.call("icons") as r:
            self.assertIn("state", json.loads(r.read()))

    def test_hidden_beacon_is_recorded(self):
        before = time.time()
        with self.call("visibility", body={"hidden": True}) as r:
            self.assertEqual(r.status, 204)
        self.assertGreaterEqual(self.state.hidden_at(), before)


class Page(unittest.TestCase):
    def test_no_letter_icons(self):
        self.assertNotRegex(PAGE, r"class=\"mark\"[^>]*>[A-Za-z]<")
        self.assertNotIn("letter(", PAGE)

    def test_logo_and_app_icons_embedded(self):
        self.assertIn("data:image/png;base64,", PAGE)
        assets = os.path.join(os.path.dirname(__file__), "..", "altpair", "assets")
        names = set(os.listdir(assets))
        self.assertIn("altload.png", names)
        self.assertIn("app-altstore.png", names)
        self.assertGreaterEqual(len(re.findall(r"data:image/png;base64,", PAGE)), 8)

    def test_vpn_wording(self):
        self.assertIn("LocalDevVPN", PAGE)
        self.assertIn("WireGuard", PAGE)
        self.assertIn("Another VPN is on", PAGE)


if __name__ == "__main__":
    unittest.main()
