# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Loopback-only HTTP service for altpair's in-a-Shell page."""

import json
import hmac
import os
import secrets
import threading
import time
import fcntl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit
from urllib.request import Request, urlopen

from . import languages, uploads
from . import state as disk_state
from .page import PAGE


def _version():
    from . import __version__
    return __version__


def catalog_listing():
    from .catalog import listing
    return listing()

SCREENS = frozenset({
    "guide", "install", "pairing", "apps", "settings", "about", "signin",
})
TABS = frozenset({"install", "apps", "settings"})
THEMES = frozenset({"system", "light", "dark"})
ALLOWED_ACTIONS = frozenset({
    "pair.start", "pair.cancel", "open.settings", "open.shortcuts",
    "open.livecontainer", "open.developer-mode", "open.wireguard",
    "open.altload-tunnel", "open.discord", "guide.skip", "guide.show", "pair.return",
    "theme.set", "account.sign-in", "account.answer", "account.choose-team",
    "account.sign-out", "app.install", "app.install-url", "apps.refresh", "app.remove",
    "job.answer", "job.cancel", "job.dismiss", "cert.list", "cert.revoke", "cert.export",
    "pairing.export", "setting.sign-in-apps", "setting.check-updates", "update.check",
})
# What an action carries: a text and its longest length, or bool.
OPTIONS = "options"
FIELDS = {
    "theme.set": {"theme": 16},
    "account.sign-in": {"email": 320, "password": 4096},
    "account.answer": {"answer": 64},
    "account.choose-team": {"team_id": 128},
    "app.install": {"key": 64, OPTIONS: dict},
    "app.install-url": {"url": 2048, OPTIONS: dict},
    "app.install-upload": {"file": 64, "name": 200, OPTIONS: dict},
    "app.install-source": {"link": 2048, "bundle_id": 256, "version": 64, OPTIONS: dict},
    "app.install-certificate": {"file": 64, "name": 200, "p12": 64, "profile": 64, "password": 400, OPTIONS: dict},
    "apps.refresh": {"bundle_id": 256},
    "app.remove": {"bundle_id": 256},
    "app.jit": {"bundle_id": 256},
    "app.backup": {"bundle_id": 256},
    "app.restore": {"bundle_id": 256, "file": 64},
    "app.skip-update": {"bundle_id": 256, "version": 64},
    "job.answer": {"answer": 200},
    "cert.revoke": {"serial": 128},
    "appid.delete": {"id": 128},
    "crash.open": {"file": 300},
    "source.add": {"link": 2048},
    "source.remove": {"link": 2048},
    "source.search": {"link": 2048, "words": 100},
    "setting.sign-in-apps": {"on": bool},
    "setting.check-updates": {"on": bool},
}
ALLOWED_ACTIONS = ALLOWED_ACTIONS | frozenset(FIELDS) | frozenset({
    "appid.list", "device.list", "group.list", "crash.list", "source.list", "history.list", "history.clear",
})
# The page's choices for an install, all optional.
OPTION_FIELDS = {"remove_extensions": bool, "main_profile": bool, "increased_memory": bool, "icon": 64, "name": 60,
                 "identifier": 155}
MAX_REQUEST = 64 * 1024
TOKEN_HEADER = "X-AltPair-Token"


def _fits(value, kind):
    return isinstance(value, bool) if kind is bool else isinstance(value, str) and len(value) <= kind


def _valid_options(options):
    if not isinstance(options, dict):
        return False
    rest = dict(options)
    tweaks = rest.pop("tweaks", [])
    return (
        all(k in OPTION_FIELDS and _fits(v, OPTION_FIELDS[k]) for k, v in rest.items())
        and isinstance(tweaks, list) and len(tweaks) <= 20
        and all(isinstance(t, list) and len(t) == 2 and all(_fits(x, 200) for x in t) for t in tweaks)
    )


def _valid_action(payload):
    action = payload.get("action")
    if not isinstance(action, str) or action not in ALLOWED_ACTIONS:
        return False
    fields = FIELDS.get(action, {})
    given = set(payload) - {"action"}
    if given - set(fields) or set(fields) - given - {OPTIONS}:
        return False
    if OPTIONS in payload and not _valid_options(payload[OPTIONS]):
        return False
    return all(_fits(payload[k], fields[k]) for k in given if k != OPTIONS) and payload.get("theme", "dark") in THEMES


class ServerInstance:
    def __init__(self, descriptor, owned, existing_url=""):
        self.descriptor = descriptor
        self.owned = owned
        self.existing_url = existing_url

    def publish(self, url):
        if not self.owned:
            raise RuntimeError("another altpair instance owns the server")
        disk_state.write_private(
            disk_state.path("server.json"),
            json.dumps({"pid": os.getpid(), "url": url}),
        )

    def close(self):
        if self.descriptor is None:
            return
        if self.owned:
            try:
                details = json.loads(disk_state.read_text("server.json") or "{}")
                if details.get("pid") == os.getpid():
                    os.remove(disk_state.path("server.json"))
            except (OSError, ValueError):
                pass
        fcntl.flock(self.descriptor, fcntl.LOCK_UN)
        os.close(self.descriptor)
        self.descriptor = None


def claim_server_instance():
    os.makedirs(disk_state.home(), mode=0o700, exist_ok=True)
    descriptor = os.open(disk_state.path("server.lock"), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(descriptor)
        url = ""
        for _ in range(10):
            try:
                details = json.loads(disk_state.read_text("server.json") or "{}")
                candidate = details.get("url", "")
                parts = urlsplit(candidate)
                if parts.scheme != "http" or parts.hostname != "127.0.0.1" or not parts.path.endswith("/"):
                    raise ValueError("invalid instance address")
                token = parts.path.strip("/").split("/", 1)[0]
                request = Request(candidate + "state", headers={TOKEN_HEADER: token})
                with urlopen(request, timeout=1) as response:
                    if response.status == 200 and isinstance(json.load(response), dict):
                        url = candidate
                        break
            except (OSError, ValueError, TypeError):
                time.sleep(0.1)
        return ServerInstance(None, False, url)
    return ServerInstance(descriptor, True)


class PageState:
    def __init__(self, mock=False):
        self._lock = threading.Lock()
        self._mock = bool(mock)
        self._pairing = {
            "status": "not-paired",
            "code": "",
            "message": "Start pairing to connect this device.",
            "attempt": 0,
            "reason": "",
        }
        self._vpn = "connected" if self._mock else "checking"
        self._hidden_at = 0.0
        self.on_visible = None
        self.icons = None
        self._tunnel_ports = {51820: "starting", 51842: "starting"}
        settings = disk_state.settings()
        last_tab = settings.get("last_tab", "install")
        self._tab = last_tab if last_tab in TABS else "install"
        self._screen = self._tab
        self._theme = settings.get("appearance", "system")
        if self._theme not in THEMES:
            self._theme = "system"
        self._guide_complete = settings.get("guide_complete") is True
        self._job = None
        self._developer_mode = None
        self._last_install = None
        self._notice = None
        self._certificates = None
        self._lists = {}
        self._sign_in_apps = settings.get("sign_in_apps", True) is not False
        self._check_updates = settings.get("check_updates", True) is not False
        self._update = ""
        self._signin = {
            "status": "signed-in" if disk_state.read_bytes("account.plist") else "signed-out",
            "email": "",
            "message": "",
            "choices": [],
            "team": "",
            "team_name": "",
            "retry_after": 0,
        }

    # --- jobs (install, refresh, remove, certificates) ---------------------------------

    def start_job(self, kind, title, app):
        with self._lock:
            self._job = {"kind": kind, "title": str(title)[:160], "app": dict(app), "stage": "connect",
                         "message": "Starting", "progress": 0, "done": False, "ok": None,
                         "result": "", "question": None, "apps": [], "started": int(time.time())}

    def update_job(self, **changes):
        with self._lock:
            if self._job is None:
                return
            for k, v in changes.items():
                if k in ("stage", "message", "progress", "question"):
                    self._job[k] = v
                    if k == "stage":
                        self._job["progress"] = changes.get("progress", 0)

    def set_job_apps(self, apps):
        with self._lock:
            if self._job is not None:
                self._job["apps"] = [{"bundle_id": i, "name": n, "state": "waiting"} for i, n in apps]

    def set_job_app(self, bundle_id, how):
        with self._lock:
            for app in (self._job or {}).get("apps", ()):
                if app["bundle_id"] == bundle_id:
                    app["state"] = how

    def set_list(self, name, items=None, error="", loading=False):
        """A list the page asked for. The last one stays while a new one loads."""
        with self._lock:
            before = self._lists.get(name, {})
            self._lists[name] = {"items": before.get("items") if loading or error else items, "error": str(error)[:400],
                                 "loading": bool(loading), "at": time.time()}

    def lists(self):
        with self._lock:
            return json.loads(json.dumps(self._lists))

    def end_job(self, ok, result):
        with self._lock:
            if self._job is None:
                return
            self._job.update(done=True, ok=bool(ok), result=str(result)[:600], question=None,
                             progress=100 if ok else self._job["progress"])

    def dismiss_job(self):
        with self._lock:
            if self._job is not None and self._job["done"]:
                self._job = None

    def job_active(self):
        with self._lock:
            return self._job is not None and not self._job["done"]

    def set_vpn(self, status):
        if status not in ("checking", "connected", "off", "other"):
            raise ValueError("unknown VPN status")
        with self._lock:
            self._vpn = status

    def mark_hidden(self):
        with self._lock:
            self._hidden_at = time.time()

    def hidden_at(self):
        with self._lock:
            return self._hidden_at

    def set_developer_mode(self, on):
        with self._lock:
            self._developer_mode = on if isinstance(on, bool) else None

    def developer_mode(self):
        with self._lock:
            return self._developer_mode

    def set_last_install(self, info):
        with self._lock:
            self._last_install = dict(info)

    def set_notice(self, text, ok=True):
        with self._lock:
            self._notice = {"text": str(text)[:600], "ok": bool(ok), "at": time.time()}

    def set_certificates(self, listed):
        with self._lock:
            self._certificates = list(listed)[:20]

    def set_screen(self, screen):
        if screen not in SCREENS:
            raise ValueError("unknown screen")
        with self._lock:
            self._screen = screen
            if screen in TABS:
                self._tab = screen
        if screen in TABS:
            disk_state.update_settings({"last_tab": screen})

    def set_sign_in_apps(self, on):
        with self._lock:
            self._sign_in_apps = bool(on)
        disk_state.update_settings({"sign_in_apps": bool(on)})

    def sign_in_apps(self):
        with self._lock:
            return self._sign_in_apps

    def set_check_updates(self, on):
        with self._lock:
            self._check_updates = bool(on)
        disk_state.update_settings({"check_updates": bool(on)})

    def check_updates(self):
        with self._lock:
            return self._check_updates

    def set_update(self, text):
        with self._lock:
            self._update = str(text)[:300]

    def set_theme(self, theme):
        if theme not in THEMES:
            raise ValueError("unknown appearance")
        with self._lock:
            self._theme = theme
        disk_state.update_settings({"appearance": theme})

    def set_guide_complete(self, complete=True):
        with self._lock:
            self._guide_complete = bool(complete)
        disk_state.update_settings({"guide_complete": bool(complete)})

    def set_signin(
        self, status, email="", message="", choices=None, team="", team_name="", retry_after=0
    ):
        if status not in {"signed-out", "signing-in", "verification", "team-choice", "signed-in", "error"}:
            raise ValueError("unknown sign-in status")
        with self._lock:
            self._signin = {
                "status": status,
                "email": str(email)[:320],
                "message": str(message)[:300],
                "choices": list(choices or ())[:20],
                "team": str(team)[:128],
                "team_name": str(team_name)[:160],
                "retry_after": max(0, int(retry_after)),
            }

    def snapshot(self):
        with self._lock:
            pairing = dict(self._pairing)
            tunnel = {str(port): status for port, status in self._tunnel_ports.items()}
            screen, tab, theme = self._screen, self._tab, self._theme
            guide_complete = self._guide_complete
            signin = dict(self._signin)
            job = json.loads(json.dumps(self._job)) if self._job else None
            lists = {name: found["at"] for name, found in self._lists.items()}
            developer_mode = self._developer_mode
            last_install = self._last_install
            notice = self._notice if self._notice and time.time() - self._notice["at"] < 20 else None
            certificates = self._certificates
            sign_in_apps = self._sign_in_apps
            check_updates, update = self._check_updates, self._update
            vpn = self._vpn
        account = {"signed_in": False, "email": ""}
        try:
            from .apple.gsa import Account
            saved_account = Account.load()
            if saved_account is not None:
                account = {"signed_in": True, "email": saved_account.email}
                if signin["status"] == "signed-out":
                    signin.update(status="signed-in", email=saved_account.email)
        except (ImportError, OSError, ValueError):
            pass
        if signin["status"] == "signed-in" and not account["signed_in"]:
            account = {"signed_in": True, "email": signin.get("email", "")}
        if self._mock and developer_mode is None:
            developer_mode = True
        apps, apps_error = [], False
        try:
            from .install_ops import InstallError, installed
            apps = [
                {
                    "bundle_id": entry.bundle_id,
                    "name": entry.name,
                    "version": entry.version,
                    "expires": entry.expires,
                    "icon_url": entry.shown_icon(),
                    "kind": entry.kind,
                    "signer": entry.signer,
                    "origin": entry.origin,
                    "original_id": entry.original_id,
                }
                for entry in installed()
            ]
        except ImportError:
            pass
        except (InstallError, OSError, ValueError):
            apps_error = True
        tunnel_ready = vpn == "connected" or any(value == "connected" for value in tunnel.values())
        return {
                "schema": 1,
                "version": _version(),
                "screen": screen,
                "tab": tab,
                "appearance": theme,
                "guide_complete": guide_complete,
                "pairing": pairing,
                "tunnel": tunnel,
                "vpn": {"status": vpn},
                "developer_mode": developer_mode,
                "account": account,
                "signin": signin,
                "apps": apps,
                "apps_error": apps_error,
                "job": job,
                "catalog": catalog_listing(),
                "last_install": last_install,
                "notice": notice,
                "certificates": certificates,
                "sign_in_apps": sign_in_apps,
                "check_updates": check_updates,
                "update": update,
                "lists": lists,
                "ready": {
                    "tunnel": tunnel_ready,
                    "pairing": pairing["status"] == "paired",
                    "developer_mode": developer_mode,
                    "account": account["signed_in"],
                },
                "capabilities": {
                    "sign_in": True,
                    "install": True,
                    "refresh": True,
                    "manage_apps": True,
                    "certificate": True,
                },
            }

    def set_tunnel_port(self, port, status):
        if port not in self._tunnel_ports:
            raise ValueError("unknown tunnel port")
        with self._lock:
            self._tunnel_ports[port] = str(status)[:160]

    def set_pairing(self, status, code="", message="", attempt=0, reason=""):
        if status not in {"not-paired", "starting", "waiting", "code", "wrong", "paired", "failed", "cancelled"}:
            raise ValueError("unknown pairing status")
        if code and (len(code) != 6 or not code.isdigit()):
            raise ValueError("invalid pairing code")
        with self._lock:
            self._pairing = {
                "status": status,
                "code": code,
                "message": str(message)[:300],
                "attempt": max(0, int(attempt)),
                "reason": str(reason)[:32],
            }


def create_server(state=None, port=0, on_action=None):
    state = state or PageState()
    token = secrets.token_urlsafe(32)
    prefix = "/" + token
    expected_host = "127.0.0.1"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, _format, *_args):
            return

        def _send(self, status, content_type, body):
            if isinstance(body, str):
                body = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; script-src 'unsafe-inline'; "
                "style-src 'unsafe-inline'; connect-src 'self'; "
                "img-src data:; base-uri 'none'; form-action 'none'; "
                "frame-ancestors 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def _valid_local_request(self):
            host = self.headers.get("Host", "")
            port = self.server.server_address[1]
            if host != "%s:%d" % (expected_host, port):
                return False
            origin = self.headers.get("Origin")
            if origin:
                parts = urlsplit(origin)
                try:
                    origin_port = parts.port
                except ValueError:
                    return False
                if (
                    parts.scheme != "http"
                    or parts.hostname != expected_host
                    or origin_port != port
                    or parts.path
                    or parts.query
                    or parts.fragment
                ):
                    return False
            return True

        def _valid_api_token(self):
            supplied = self.headers.get(TOKEN_HEADER, "")
            return bool(supplied) and hmac.compare_digest(supplied, token)

        def _route(self):
            path = urlsplit(self.path).path
            if path == prefix or path == prefix + "/":
                return "page"
            if path == prefix + "/action":
                return "action"
            if path == prefix + "/state":
                return "state"
            if path == prefix + "/license":
                return "license"
            if path == prefix + "/notices":
                return "notices"
            if path == prefix + "/visibility":
                return "visibility"
            if path == prefix + "/icons":
                return "icons"
            if path == prefix + "/lists":
                return "lists"
            if path.startswith(prefix + "/upload/"):
                return "upload"
            if path.startswith(prefix + "/words/"):
                return "words"
            return None

        def do_GET(self):
            if not self._valid_local_request():
                self._send(403, "text/plain; charset=utf-8", "Forbidden")
                return
            route = self._route()
            if route == "page":
                self._send(200, "text/html; charset=utf-8", PAGE)
                return
            if route == "state":
                if not self._valid_api_token():
                    self._send(403, "text/plain; charset=utf-8", "Forbidden")
                    return
                self._send(200, "application/json; charset=utf-8", json.dumps(state.snapshot()))
                return
            if route == "lists":
                if not self._valid_api_token():
                    self._send(403, "text/plain; charset=utf-8", "Forbidden")
                    return
                self._send(200, "application/json; charset=utf-8", json.dumps(state.lists()))
                return
            if route == "icons":
                if not self._valid_api_token():
                    self._send(403, "text/plain; charset=utf-8", "Forbidden")
                    return
                found = state.icons.snapshot() if state.icons is not None else {"state": "off", "icons": {}}
                self._send(200, "application/json; charset=utf-8", json.dumps(found))
                return
            if route == "words":
                if not self._valid_api_token():
                    self._send(403, "text/plain; charset=utf-8", "Forbidden")
                    return
                wanted = unquote(urlsplit(self.path).path.rsplit("/", 1)[1]).split(",")
                self._send(200, "application/json; charset=utf-8", json.dumps(languages.find(wanted)))
                return
            if route in ("license", "notices"):
                name = "LICENSE" if route == "license" else "THIRD_PARTY_NOTICES.md"
                candidates = (
                    Path(__file__).resolve().parent.parent / name,
                    Path(os.path.expanduser("~/Documents/.altpair/app")) / name,
                    Path(os.path.expanduser("~/Documents/bin")) / name,
                    Path(os.path.expanduser("~/Documents/.altpair")) / name,
                )
                for path in candidates:
                    try:
                        body = path.read_bytes()
                        self._send(200, "text/plain; charset=utf-8", body)
                        return
                    except OSError:
                        continue
                self._send(404, "text/plain; charset=utf-8", name + " is not installed")
                return
            self._send(404, "text/plain; charset=utf-8", "Not found")

        def _upload(self):
            """A file chosen on the page: /upload/<kind>/<its name>."""
            parts = [unquote(p) for p in urlsplit(self.path).path[len(prefix + "/upload/"):].split("/")]
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if len(parts) != 2:
                    raise ValueError
                if parts[0] == "icon":
                    if not 0 < length <= uploads.KINDS["icon"][1]:
                        raise uploads.UploadError("That picture is too large.")
                    from . import icons
                    name = icons.save_custom_icon(self.rfile.read(length))
                else:
                    name = uploads.save(parts[0], parts[1], length, self.rfile.read)
            except (ValueError, OSError, uploads.UploadError) as e:
                self.close_connection = True
                self._send(400, "text/plain; charset=utf-8", str(e) or "That file can't be used.")
                return
            self._send(200, "application/json; charset=utf-8", json.dumps({"file": name}))

        def do_POST(self):
            if not self._valid_local_request():
                self._send(403, "text/plain; charset=utf-8", "Forbidden")
                return
            route = self._route()
            if route not in ("action", "visibility", "upload"):
                self._send(404, "text/plain; charset=utf-8", "Not found")
                return
            if not self._valid_api_token():
                self._send(403, "text/plain; charset=utf-8", "Forbidden")
                return
            if route == "upload":
                self._upload()
                return
            if route == "visibility":
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length < 1 or length > 256:
                        raise ValueError
                    hidden = json.loads(self.rfile.read(length)).get("hidden")
                    if not isinstance(hidden, bool):
                        raise ValueError
                except (ValueError, AttributeError):
                    self._send(400, "text/plain; charset=utf-8", "Invalid request")
                    return
                if hidden:
                    state.mark_hidden()
                elif state.on_visible is not None:
                    state.on_visible()
                self._send(204, "application/json; charset=utf-8", b"")
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send(400, "text/plain; charset=utf-8", "Invalid request")
                return
            if length < 1 or length > MAX_REQUEST:
                self._send(413, "text/plain; charset=utf-8", "Request too large")
                return
            try:
                payload = json.loads(self.rfile.read(length))
                if not isinstance(payload, dict):
                    raise ValueError
                if set(payload) == {"screen"} and isinstance(payload["screen"], str):
                    state.set_screen(payload["screen"])
                elif _valid_action(payload):
                    if on_action is None:
                        self._send(503, "text/plain; charset=utf-8", "Action unavailable")
                        return
                    action = payload if len(payload) > 1 or payload["action"].startswith("account.") else payload["action"]
                    try:
                        action_result = on_action(action)
                    finally:
                        if "password" in payload:
                            payload["password"] = ""
                    if action_result is False:
                        self._send(503, "text/plain; charset=utf-8", "Could not open the requested app.")
                        return
                else:
                    raise ValueError
            except (ValueError, KeyError, TypeError, UnicodeError, json.JSONDecodeError):
                self._send(400, "text/plain; charset=utf-8", "Invalid action")
                return
            self._send(204, "application/json; charset=utf-8", b"")

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    server.token = token
    server.page_state = state
    server.url = "http://127.0.0.1:%d/%s/" % (server.server_address[1], token)
    return server


def start_server(state=None, port=0, on_action=None):
    server = create_server(state=state, port=port, on_action=on_action)
    thread = threading.Thread(target=server.serve_forever, name="altpair-page", daemon=True)
    thread.start()
    return server, thread
