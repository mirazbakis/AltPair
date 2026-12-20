# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Small controller connecting the local page to the pairing flow."""

import threading

from . import ashell, awake
from .log import line as log
from .log import redact
from .randomness import pairing_code

APP_URLS = {
    "open.settings": "App-Prefs:root=General&path=VPN",
    "open.shortcuts": "shortcuts://",
    "open.livecontainer": "livecontainer://",
    "open.developer-mode": "App-Prefs:root=Privacy&path=DEVELOPER_MODE",
    "open.wireguard": "wireguard://",
    "open.altload-tunnel": "https://altload.org/AltLoad.conf",
}


class PairingController:
    def __init__(self, page_state, mock=False, team_id="", choose_team=False):
        self.page_state = page_state
        self.mock = bool(mock)
        from .signin import SignInController
        self.account = SignInController(
            page_state, mock=mock, team_id=team_id, choose_team=choose_team
        )
        from .jobs import Jobs
        self.jobs = Jobs(page_state, self.account, mock=mock)
        self.flow = None
        if not self.mock:
            from .pairing import flow
            self.flow = flow
            flow.adopt_legacy_pairing()
            if flow.load_record() is not None:
                page_state.set_pairing("paired", message="This device is paired.")
        self._lock = threading.Lock()
        self._thread = None
        self._cancel = None
        self._attempts = 0
        self._release_awake = None

    def __call__(self, action):
        if isinstance(action, dict):
            if action.get("action") == "theme.set":
                self.page_state.set_theme(action["theme"])
                return
            if action.get("action", "").startswith("account."):
                return self.account.action(action)
            return self._job_action(action)
        if action in ("job.cancel", "job.dismiss", "cert.list", "cert.export", "pairing.export",
                      "update.check"):
            return self._job_action({"action": action})
        if action == "pair.return":
            return
        if action in APP_URLS:
            return ashell.open_url(APP_URLS[action], self.page_state.hidden_at)
        if action == "guide.skip":
            self.page_state.set_guide_complete()
            self.page_state.set_screen("install")
            return
        if action == "guide.show":
            self.page_state.set_guide_complete(False)
            self.page_state.set_screen("guide")
            return
        if action == "pair.cancel":
            with self._lock:
                if self._cancel is not None:
                    self._cancel.set()
                else:
                    self.page_state.set_pairing(
                        "not-paired", message="No pairing session is running."
                    )
            return
        if action != "pair.start":
            raise ValueError("unknown action")
        if self.mock:
            with self._lock:
                if self._thread is not None and self._thread.is_alive():
                    return
                cancel = threading.Event()
                self._cancel = cancel
                self.page_state.set_pairing("waiting", message="Waiting for Settings.")
                self._thread = threading.Thread(
                    target=self._run_mock,
                    args=(cancel,),
                    name="altpair-mock-pairing",
                    daemon=True,
                )
                self._thread.start()
            return
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._attempts += 1
            attempt = self._attempts
            cancel = threading.Event()
            self._cancel = cancel
            self._hold()
            self.page_state.set_pairing("starting", message="Starting pairing.", attempt=attempt)
            self._thread = threading.Thread(
                target=self._run,
                args=(cancel, attempt),
                name="altpair-pairing",
                daemon=True,
            )
            self._thread.start()

    def _run_mock(self, cancel):
        import time
        from .log import line as log
        try:
            log("Mock pairing: simulating device response.")
            if cancel.wait(1):
                return
            self.page_state.set_pairing(
                "code", code=pairing_code(), message="Enter this code on your device.", attempt=1
            )
            if cancel.wait(8):
                return
            self.page_state.set_pairing("paired", message="This iPhone is paired.")
        finally:
            if cancel.is_set():
                self.page_state.set_pairing("cancelled", message="Pairing cancelled.")
            with self._lock:
                if self._cancel is cancel:
                    self._cancel = None
                    self._thread = None

    def _run(self, cancel, attempt):
        flow = self.flow
        try:
            flow.run(lambda kind, value: self._on_event(kind, value, attempt), cancelled=cancel)
        except flow.Failed as error:
            message = redact(error)
            log("pair: " + message)
            if error.reason == "cancelled":
                self.page_state.set_pairing("cancelled", message=message, attempt=attempt)
            else:
                self.page_state.set_pairing("failed", message=message, attempt=attempt, reason=error.reason)
        except (OSError, ImportError, ValueError) as error:
            message = redact(error)
            log("pair: " + message)
            self.page_state.set_pairing("failed", message=message, attempt=attempt, reason="error")
        finally:
            self._release_keep_alive()
            with self._lock:
                if self._cancel is cancel:
                    self._cancel = None
                    self._thread = None

    def _on_event(self, kind, value, attempt):
        if kind == "waiting":
            self.page_state.set_pairing(
                "waiting", message="Waiting for Settings to connect.", attempt=attempt
            )
        elif kind == "code":
            code, attempt = value
            self.page_state.set_pairing(
                "code", code=code, message="Enter this code on your device.",
                attempt=attempt,
            )
        elif kind == "wrong":
            self.page_state.set_pairing(
                "wrong",
                message="That code was wrong. Tap “Pair with AltLoad” on the iPhone again to get a new code. "
                        "Tries left: %d." % value,
                attempt=attempt,
            )
        elif kind == "paired":
            self.page_state.set_pairing("paired", message="Device paired.")

    def _hold(self):
        if self._release_awake is None:
            self._release_awake = awake.hold()

    def _release_keep_alive(self):
        with self._lock:
            release, self._release_awake = self._release_awake, None
        if release is not None:
            release()

    def look_for_update(self, by_hand=False):
        """On opening, unless it is turned off in Settings, and from Check Now."""
        if self.mock or not (by_hand or self.page_state.check_updates()):
            return
        from . import __main__ as main, install, updates
        try:
            found = updates.look(main.INSTALL_SCRIPT_URL)
        except (install.InstallError, OSError, ValueError):
            if by_hand:
                self.page_state.set_notice("Couldn't check for updates. Try again later.", ok=False)
            return
        self.page_state.set_update(found)
        if found or by_hand:
            self.page_state.set_notice(found or "altpair is up to date.")

    def _job_action(self, request):
        from .jobs import JobError
        name = request.get("action")
        jobs = self.jobs
        sign_in = self.page_state.sign_in_apps()
        try:
            if name == "app.install":
                started = jobs.install_app(request["key"], sign_in)
            elif name == "app.install-url":
                started = jobs.install_url(request["url"], sign_in)
            elif name == "apps.refresh":
                started = jobs.refresh(request["bundle_id"])
            elif name == "app.remove":
                started = jobs.remove(request["bundle_id"])
            elif name == "cert.revoke":
                started = jobs.revoke(request["serial"])
            elif name == "cert.export":
                started = jobs.export_certificate()
            elif name == "job.answer":
                return jobs.answer(request["answer"])
            elif name == "job.cancel":
                jobs.cancel()
                return True
            elif name == "job.dismiss":
                self.page_state.dismiss_job()
                return True
            elif name == "setting.sign-in-apps":
                self.page_state.set_sign_in_apps(request["on"])
                return True
            elif name == "setting.check-updates":
                self.page_state.set_check_updates(request["on"])
                return True
            elif name == "update.check":
                threading.Thread(target=self.look_for_update, args=(True,), daemon=True).start()
                return True
            elif name == "pairing.export":
                self.page_state.set_notice(jobs.export_pairing())
                return True
            elif name == "cert.list":
                threading.Thread(target=self._list_certificates, daemon=True).start()
                return True
            else:
                raise ValueError("unknown action")
        except JobError as e:
            self.page_state.set_notice(str(e), ok=False)
            return True
        if started is False:
            self.page_state.set_notice("Something else is running. Wait for it to finish.", ok=False)
        return True

    def _list_certificates(self):
        try:
            self.page_state.set_certificates(self.jobs.certificates())
        except Exception as e:
            log("certificates: " + str(e))
            self.page_state.set_notice("Couldn't load the certificates. Sign in and try again.", ok=False)

    def close(self):
        with self._lock:
            if self._cancel is not None:
                self._cancel.set()
        self.account.close()
        self.jobs.close()
        self._release_keep_alive()
