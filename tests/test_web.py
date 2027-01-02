# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.

import json
from pathlib import Path
import re
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from types import SimpleNamespace
from unittest.mock import patch

from altpair.page import PAGE
from altpair.randomness import pairing_code
from altpair.signin import SignInController
from altpair.apple import gsa, portal
from altpair import state as private_state
from altpair.web import ALLOWED_ACTIONS, FIELDS, MAX_REQUEST, PageState, claim_server_instance, disk_state, start_server


def api_headers(server, **overrides):
    headers = {"X-AltPair-Token": server.token}
    headers.update(overrides)
    return headers


class PageServerTests(unittest.TestCase):
    def setUp(self):
        self.temporary_home = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_home.cleanup)
        patcher = patch.object(disk_state, "home", return_value=self.temporary_home.name)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.server, _ = start_server()
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.server.server_close)

    def test_serves_self_contained_page_and_private_license(self):
        with urlopen(self.server.url) as response:
            page = response.read().decode("utf-8")
            self.assertEqual(response.status, 200)
            self.assertIn("altpair", page)
            self.assertIn("id=\"settings\"", page)
            self.assertIn("X-AltPair-Token", page)
            self.assertIn("default-src 'none'", response.headers["Content-Security-Policy"])

        with urlopen(self.server.url + "license") as response:
            license_text = response.read().decode("utf-8")
        self.assertIn("GNU AFFERO GENERAL PUBLIC LICENSE", license_text)

    def test_action_changes_only_to_known_screen(self):
        request = Request(
            self.server.url + "action",
            data=json.dumps({"screen": "settings"}).encode(),
            headers=api_headers(self.server, **{"Content-Type": "application/json"}),
            method="POST",
        )
        with urlopen(request) as response:
            self.assertEqual(response.status, 204)
        with urlopen(Request(self.server.url + "state", headers=api_headers(self.server))) as response:
            current = json.load(response)
        self.assertEqual(current["screen"], "settings")
        self.assertEqual(current["pairing"]["status"], "not-paired")

        invalid = Request(
            self.server.url + "action",
            data=json.dumps({"screen": "delete-all"}).encode(),
            headers=api_headers(self.server, **{"Content-Type": "application/json"}),
            method="POST",
        )
        with self.assertRaises(HTTPError) as error:
            urlopen(invalid)
        self.assertEqual(error.exception.code, 400)
        error.exception.close()

    def test_unrecognized_token_is_not_served(self):
        with self.assertRaises(HTTPError) as error:
            urlopen(self.server.url.replace(self.server.token, "not-the-token"))
        self.assertEqual(error.exception.code, 404)
        error.exception.close()

    def test_pair_action_is_allowlisted_and_dispatched(self):
        state = PageState()
        actions = []
        server, _ = start_server(state=state, on_action=actions.append)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        request = Request(
            server.url + "action",
            data=json.dumps({"action": "pair.start"}).encode(),
            headers=api_headers(server, **{"Content-Type": "application/json"}),
            method="POST",
        )
        with urlopen(request) as response:
            self.assertEqual(response.status, 204)
        self.assertEqual(actions, ["pair.start"])

        state.set_pairing("code", code="482917", message="Enter the code.")
        self.assertEqual(state.snapshot()["pairing"]["code"], "482917")
        with self.assertRaises(ValueError):
            state.set_pairing("code", code="12")

    def test_page_has_no_demo_copy_and_only_real_actions(self):
        self.assertNotRegex(PAGE.lower(), r"\bdemo\b|\bpreview\b|sample data|data-action=[\"']demo")
        page_actions = set(re.findall(r'data-action="([^"]+)"', PAGE))
        self.assertTrue(page_actions)
        self.assertLessEqual(page_actions, ALLOWED_ACTIONS)

    def test_state_snapshot_has_stable_shape_without_mock_marker(self):
        with urlopen(Request(self.server.url + "state", headers=api_headers(self.server))) as response:
            snapshot = json.load(response)
        self.assertEqual(snapshot["schema"], 1)
        self.assertEqual(snapshot["screen"], "install")
        self.assertEqual(
            set(snapshot),
            {
                "schema", "screen", "tab", "appearance", "guide_complete",
                "pairing", "tunnel", "developer_mode", "account", "apps",
                "signin", "apps_error", "job", "ready", "capabilities",
                "version", "catalog", "last_install", "notice", "certificates", "sign_in_apps", "vpn",
                "check_updates", "update", "lists", "accounts", "anisette", "client_config", "ios", "direct", "jit", "location", "options",
            },
        )
        self.assertEqual(set(snapshot["pairing"]), {"status", "code", "message", "attempt", "reason"})

    def test_tunnel_is_not_ready_just_because_responder_ports_listen(self):
        state = PageState()
        state.set_tunnel_port(51820, "listening")
        state.set_tunnel_port(51842, "listening")
        self.assertFalse(state.snapshot()["ready"]["tunnel"])
        state.set_tunnel_port(51820, "connected")
        self.assertTrue(state.snapshot()["ready"]["tunnel"])

    def test_pairing_code_uses_secure_random_source_and_six_digits(self):
        with patch("altpair.randomness.secrets.randbelow", return_value=482917) as random_below:
            self.assertEqual(pairing_code(), "482917")
        random_below.assert_called_once_with(1_000_000)
        with patch("altpair.randomness.secrets.randbelow", return_value=7):
            self.assertEqual(pairing_code(), "000007")

    def test_every_allowlisted_action_is_dispatchable(self):
        actions = []
        server, _ = start_server(on_action=actions.append)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        for action in sorted(ALLOWED_ACTIONS):
            payload = {
                "theme.set": {"action": action, "theme": "system"},
                "account.sign-in": {"action": action, "email": "test@example.invalid", "password": "test"},
                "account.answer": {"action": action, "answer": "123456"},
                "account.choose-team": {"action": action, "team_id": "TEAM"},
                "app.install": {"action": action, "key": "altload"},
                "app.install-url": {"action": action, "url": "https://example.invalid/a.ipa"},
                "apps.refresh": {"action": action, "bundle_id": ""},
                "app.remove": {"action": action, "bundle_id": "com.example.app"},
                "job.answer": {"action": action, "answer": "Cancel"},
                "cert.revoke": {"action": action, "serial": "ABC"},
                "setting.sign-in-apps": {"action": action, "on": False},
                "setting.check-updates": {"action": action, "on": False},
            }.get(action) or {"action": action, **{
                k: False if kind is bool else {} if kind in (dict, "config", "changes") else [["a", "b"]] if kind == "pairs" else [] if kind == "ids" else 1 if kind == "number" else [[1, 2], [3, 4]] if kind == "points" else "x"
                for k, kind in FIELDS.get(action, {}).items()}}
            request = Request(
                server.url + "action",
                data=json.dumps(payload).encode(),
                headers=api_headers(server, **{"Content-Type": "application/json"}),
                method="POST",
            )
            with urlopen(request) as response:
                self.assertEqual(response.status, 204, action)
        self.assertEqual(len(actions), len(ALLOWED_ACTIONS))

    def test_unknown_action_is_rejected(self):
        request = Request(
            self.server.url + "action",
            data=json.dumps({"action": "account.sign-in"}).encode(),
            headers=api_headers(self.server, **{"Content-Type": "application/json"}),
            method="POST",
        )
        with self.assertRaises(HTTPError) as error:
            urlopen(request)
        self.assertEqual(error.exception.code, 400)
        error.exception.close()

    def test_second_process_attaches_to_the_running_server(self):
        first = claim_server_instance()
        self.addCleanup(first.close)
        server, _ = start_server()
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        first.publish(server.url)
        second = claim_server_instance()
        self.addCleanup(second.close)
        self.assertFalse(second.owned)
        self.assertEqual(second.existing_url, server.url)

    def test_mock_state_is_not_marked_as_mock_in_the_page_state(self):
        snapshot = PageState(mock=True).snapshot()
        self.assertTrue(snapshot["ready"]["developer_mode"])
        self.assertNotIn("mock", snapshot)

    def test_api_requires_token(self):
        requests = (
            Request(self.server.url + "state"),
            Request(
                self.server.url + "action",
                data=b'{"screen":"settings"}',
                headers={"Content-Type": "application/json"},
                method="POST",
            ),
        )
        for request in requests:
            with self.subTest(method=request.get_method(), url=request.full_url):
                with self.assertRaises(HTTPError) as error:
                    urlopen(request)
                self.assertEqual(error.exception.code, 403)
                error.exception.close()

    def test_api_rejects_wrong_token(self):
        request = Request(self.server.url + "state", headers={"X-AltPair-Token": "wrong"})
        with self.assertRaises(HTTPError) as error:
            urlopen(request)
        self.assertEqual(error.exception.code, 403)
        error.exception.close()

    def test_api_rejects_wrong_host_and_origin(self):
        for header, value in (("Host", "localhost:1"), ("Origin", "http://localhost")):
            request = Request(
                self.server.url + "state",
                headers=api_headers(self.server, **{header: value}),
            )
            with self.subTest(header=header):
                with self.assertRaises(HTTPError) as error:
                    urlopen(request)
                self.assertEqual(error.exception.code, 403)
                error.exception.close()

    def test_oversized_api_body_is_rejected(self):
        request = Request(
            self.server.url + "action",
            data=b" " * (MAX_REQUEST + 1),
            headers=api_headers(self.server, **{"Content-Type": "application/json"}),
            method="POST",
        )
        with self.assertRaises(HTTPError) as error:
            urlopen(request)
        self.assertEqual(error.exception.code, 413)
        error.exception.close()

    def test_password_is_not_saved_in_state_or_logs_after_sign_in(self):
        password = "not-for-disk-Secret-8274!"
        received = []

        class FakeAppleHandler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers["Content-Length"])
                request = json.loads(self.rfile.read(length))
                received.append(request["password"])
                body = json.dumps({"email": request["email"]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, _format, *_args):
                return

        apple = ThreadingHTTPServer(("127.0.0.1", 0), FakeAppleHandler)
        apple_thread = threading.Thread(target=apple.serve_forever, daemon=True)
        apple_thread.start()
        self.addCleanup(apple.shutdown)
        self.addCleanup(apple.server_close)

        def fake_login(email, supplied_password, _ask, _status, _client):
            request = Request(
                "http://127.0.0.1:%d/sign-in" % apple.server_address[1],
                data=json.dumps({"email": email, "password": supplied_password}).encode(),
                headers={"Content-Type": "application/json"},
            )
            with urlopen(request, timeout=2) as response:
                details = json.load(response)
            account = gsa.Account(
                details["email"], "account-id", "session-token", b"session-key", b"c",
                xcode_token="developer-token", xcode_expiry_ms=int((time.time() + 3600) * 1000),
            )
            return object(), account

        team = portal.Team("TEAM-1", "Personal", "Individual", True)

        class FakePortal:
            def __init__(self, _gs, _account):
                pass

            def teams(self):
                return [team]

        with tempfile.TemporaryDirectory() as home:
            with patch.object(private_state, "home", return_value=home), \
                    patch("altpair.apple.gsa.login", side_effect=fake_login), \
                    patch("altpair.apple.portal.Portal", FakePortal):
                page_state = PageState()
                controller = SignInController(page_state)
                api, _ = start_server(state=page_state, on_action=controller.action)
                try:
                    request = Request(
                        api.url + "action",
                        data=json.dumps({
                            "action": "account.sign-in",
                            "email": "person@example.invalid",
                            "password": password,
                        }).encode(),
                        headers=api_headers(api, **{"Content-Type": "application/json"}),
                        method="POST",
                    )
                    with urlopen(request) as response:
                        self.assertEqual(response.status, 204)
                    deadline = time.monotonic() + 5
                    while time.monotonic() < deadline:
                        if page_state.snapshot()["signin"]["status"] == "signed-in":
                            break
                        time.sleep(0.01)
                    self.assertEqual(page_state.snapshot()["signin"]["status"], "signed-in")
                    self.assertEqual(received, [password])
                    self.assertNotIn(password, json.dumps(page_state.snapshot()))
                    for path in (item for item in Path(home).rglob("*") if item.is_file()):
                        self.assertNotIn(password.encode(), path.read_bytes(), str(path))
                    log_path = Path(home) / "altpair.log"
                    if log_path.exists():
                        self.assertNotIn(password, log_path.read_text(encoding="utf-8"))
                finally:
                    controller.close()
                    api.shutdown()
                    api.server_close()

    def test_team_choice_is_saved_without_plain_apple_id(self):
        controller = SignInController(PageState())
        team = SimpleNamespace(id="TEAM-1", name="Personal team")
        apple_id = "private-user@example.invalid"
        controller._save_team(apple_id, team)

        self.assertEqual(controller._saved_team(apple_id), "TEAM-1")
        saved = private_state.read_text("teams.json")
        self.assertNotIn(apple_id, saved)
        self.assertRegex(saved, r'"[0-9a-f]{64}"')

    def test_saved_session_is_reused_for_twenty_minutes(self):
        controller = SignInController(PageState())
        apple_id = "private-user@example.invalid"
        team = SimpleNamespace(id="TEAM-1", name="Personal team", free=True)
        controller._save_team(apple_id, team)
        account = SimpleNamespace(email=apple_id)
        portal_client = SimpleNamespace(teams=lambda: [team])
        with patch("altpair.apple.gsa.resume", return_value=("session", account)) as resume, \
                patch("altpair.apple.portal.Portal", return_value=portal_client), \
                patch("altpair.signin.time.monotonic", side_effect=[100, 110, 1301, 1302]):
            first = controller.session()
            second = controller.session()
            third = controller.session()

        self.assertIs(first, second)
        self.assertIsNot(second, third)
        self.assertEqual(resume.call_count, 2)


if __name__ == "__main__":
    unittest.main()
