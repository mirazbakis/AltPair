# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Apple sign-in and team selection for the page and command line."""

import hashlib
import json
import threading
import time

from . import accounts, log, state
from .http import Client

SESSION_REUSE = 20 * 60
SIGN_IN_PAUSE = 10 * 60


class SignInController:
    def __init__(self, page_state, mock=False, team_id="", choose_team=False):
        self.page_state = page_state
        self.mock = bool(mock)
        self.team_id = team_id
        self.choose_team = bool(choose_team)
        self._lock = threading.RLock()
        self._thread = None
        self._answer_event = None
        self._answer_value = None
        self._session = {}      # Apple ID -> ((gs, account, team), when)
        # Only in memory, never on disk: handed to AltStore/SideStore when they are installed.
        self._passwords = {}
        self._cooldown_until = self._read_cooldown()

    def _read_cooldown(self):
        try:
            value = json.loads(state.read_text("signin-cooldown.json") or "{}")
            return float(value.get("until", 0))
        except (ValueError, TypeError):
            return 0.0

    def _save_cooldown(self):
        state.write_private(
            state.path("signin-cooldown.json"),
            json.dumps({"until": self._cooldown_until}),
        )

    @staticmethod
    def _team_key(email):
        return hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()

    def _saved_team(self, email):
        try:
            teams = json.loads(state.read_text("teams.json") or "{}")
            entry = teams.get(self._team_key(email), {})
            return entry.get("id", "") if isinstance(entry, dict) else ""
        except (ValueError, TypeError):
            return ""

    def _save_team(self, email, team):
        path = state.path("teams.json")
        try:
            teams = json.loads(state.read_text("teams.json") or "{}")
        except ValueError:
            teams = {}
        teams[self._team_key(email)] = {"id": team.id, "name": team.name}
        state.write_private(path, json.dumps(teams, sort_keys=True))

    def begin(self, email, password, team_id="", choose_team=False):
        if not isinstance(email, str) or not email.strip() or len(email) > 320:
            self.page_state.set_signin("error", message="Enter your Apple ID.")
            return False
        if not isinstance(password, str) or not password or len(password) > 4096:
            self.page_state.set_signin("error", email=email, message="Enter your password.")
            return False
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            remaining = self._cooldown_until - time.time()
            if remaining > 0:
                self.page_state.set_signin(
                    "error", email=email,
                    message="Apple is busy. Try again in %d minutes." % max(1, int((remaining + 59) // 60)),
                    retry_after=int(self._cooldown_until),
                )
                return False
            self.page_state.set_signin("signing-in", email=email, message="Signing in to Apple.")
            self._thread = threading.Thread(
                target=self._run,
                args=(email.strip().lower(), password, team_id, bool(choose_team)),
                name="altpair-sign-in",
                daemon=True,
            )
            self._thread.start()
        return True

    def _ask(self, prompt):
        choices = [{"value": value, "label": label} for value, label in prompt.options]
        return self._wait("verification", prompt.message, choices)

    def _wait(self, status, message, choices):
        event = threading.Event()
        with self._lock:
            self._answer_event = event
            self._answer_value = None
        self.page_state.set_signin(status, message=message, choices=choices)
        event.wait()
        with self._lock:
            answer = self._answer_value
            self._answer_event = None
            self._answer_value = None
        return answer

    def answer(self, value):
        if not isinstance(value, str) or len(value) > 64:
            return False
        with self._lock:
            if self._answer_event is None:
                return False
            self._answer_value = value
            self._answer_event.set()
            return True

    def _choose_team(self, email, teams, requested, choose_team):
        saved = self._saved_team(email)
        if requested:
            team = next((item for item in teams if item.id == requested), None)
            if team is None:
                raise ValueError("That team is not available for this Apple ID.")
        elif not choose_team and saved:
            team = next((item for item in teams if item.id == saved), None)
        else:
            team = None
        if team is None and len(teams) == 1:
            team = teams[0]
        if team is None:
            choices = [
                {"value": item.id, "label": "%s (%s)" % (item.name, "free" if item.free else item.kind)}
                for item in teams
            ]
            selected = self._wait("team-choice", "Choose a team for signing.", choices)
            team = next((item for item in teams if item.id == selected), None)
            if team is None:
                raise ValueError("Choose a team to continue.")
        self._save_team(email, team)
        return team

    def _run(self, email, password, team_id, choose_team):
        with log.secret_context(password):
            if self.mock:
                self._run_mock(email)
                return
            try:
                self._run_real(email, password, team_id, choose_team)
            finally:
                password = ""

    def _run_real(self, email, password, team_id, choose_team):
        from .apple import gsa, portal
        try:
            gs, account = gsa.login(
                email, password, self._ask, self._login_status, Client(timeout=30, fresh=True)
            )
            account.save()
            accounts.add(account.email)
            teams = portal.Portal(gs, account).teams()
            if not teams:
                raise ValueError("No developer team is available.")
            team = self._choose_team(email, teams, team_id, choose_team)
            with self._lock:
                self._session[account.email] = ((gs, account, team), time.monotonic())
                self._passwords[account.email] = password
            self.page_state.set_signin(
                "signed-in", email=account.email, message="Signed in.", team=team.id,
                team_name=team.name,
            )
        except gsa.ServiceRefused:
            self._cooldown_until = time.time() + SIGN_IN_PAUSE
            try:
                self._save_cooldown()
            except OSError:
                log.line("sign-in: could not save Apple's retry pause")
            self.page_state.set_signin(
                "error", email=email, message="Apple is busy. Try again in 10 minutes.",
                retry_after=int(self._cooldown_until),
            )
        except gsa.UnknownAccount:
            self.page_state.set_signin(
                "error", email=email, message="Apple doesn't know this Apple ID. Check the address for a typo. "
                "Your password wasn't checked."
            )
        except gsa.IdentitiesRefused:
            self.page_state.set_signin(
                "error", email=email, message="Apple refused the sign-in data (-29004). This isn't about your "
                "password. Try again."
            )
        except gsa.WrongPassword:
            self.page_state.set_signin("error", email=email, message="That Apple ID or password was not accepted.")
        except gsa.NoCode:
            self.page_state.set_signin(
                "error", email=email, message="Apple could not send a code. Try another trusted device or number."
            )
        except gsa.Stop:
            self.page_state.set_signin(
                "error", email=email, message="Apple is limiting sign-ins. Wait before trying again."
            )
        except gsa.Cancelled:
            self.page_state.set_signin("signed-out", email=email, message="Sign-in cancelled.")
        except Exception as error:
            log.line("sign-in: " + type(error).__name__ + ": " + str(error))
            self.page_state.set_signin("error", email=email, message="Sign-in failed. Check your connection and try again.")
        finally:
            password = ""

    def _login_status(self, message):
        self.page_state.set_signin("signing-in", message=str(message)[:160])

    def _run_mock(self, email):
        log.line("Mock sign-in: simulated Apple response.")
        choices = [
            {"value": "devices", "label": "Send to my Apple devices"},
            {"value": "text:1", "label": "Send a text"},
            {"value": "call:1", "label": "Call me"},
        ]
        answer = self._wait("verification", "Enter a test code, or choose how to get one.", choices)
        if not answer or not answer.isdigit() or len(answer) != 6:
            self.page_state.set_signin("error", email=email, message="Enter six digits to continue.")
            return
        choices = [{"value": "mock-free-team", "label": "Personal team (free)"}]
        team = self._wait("team-choice", "Choose a team for signing.", choices)
        if team != "mock-free-team":
            self.page_state.set_signin("error", email=email, message="Choose a team to continue.")
            return
        saved = self.page_state.mock_accounts()[0]
        self.page_state.set_mock_accounts(saved + ([] if email in saved else [email]), email)
        self.page_state.set_signin(
            "signed-in", email=email, message="Signed in.", team="mock-free-team",
            team_name="Personal team",
        )

    def session(self, email=None):
        """The signed-in session of an Apple ID, by default the checked one."""
        from .apple import gsa, portal
        email = (email or accounts.default()).lower()
        with self._lock:
            found = self._session.get(email)
            if found and time.monotonic() - found[1] < SESSION_REUSE:
                return found[0]
        pair = gsa.resume(email or None)
        teams = portal.Portal(pair[0], pair[1]).teams()
        selected = self._saved_team(pair[1].email)
        team = next((item for item in teams if item.id == selected), None) or (teams[0] if teams else None)
        if team is None:
            raise RuntimeError("Choose a developer team before signing apps.")
        with self._lock:
            session = (pair[0], pair[1], team)
            self._session[email] = (session, time.monotonic())
            return session

    def password(self, email=None):
        email = (email or accounts.default()).lower()
        with self._lock:
            return self._passwords.get(email, "")

    def _team_name(self, email):
        try:
            entry = json.loads(state.read_text("teams.json") or "{}").get(self._team_key(email), {})
            return entry.get("id", ""), entry.get("name", "")
        except (ValueError, AttributeError):
            return "", ""

    def use(self, email):
        """Makes a saved Apple ID the one that signs."""
        email = str(email or "").strip().lower()
        if self.busy():
            return False
        if self.mock:
            saved = self.page_state.mock_accounts()[0]
            if email not in saved:
                return False
            self.page_state.set_mock_accounts(saved, email)
        elif not accounts.use(email):
            return False
        self._show(email)
        return True

    def forget(self, email):
        """Signs an Apple ID out. The next one in the list takes over."""
        email = str(email or "").strip().lower()
        if self.busy():
            return False
        with self._lock:
            self._passwords.pop(email, None)
            self._session.pop(email, None)
        if self.mock:
            saved, chosen = self.page_state.mock_accounts()
            saved = [e for e in saved if e != email]
            if chosen == email:
                chosen = saved[0] if saved else ""
            self.page_state.set_mock_accounts(saved, chosen)
        else:
            accounts.forget(email)
            chosen = accounts.default()
        self._show(chosen)
        return True

    def _show(self, email):
        self.page_state.forget_account_lists()
        if not email:
            self.page_state.set_signin("signed-out", message="Signed out.")
            return
        team, team_name = self._team_name(email)
        self.page_state.set_signin("signed-in", email=email, message="Signed in.", team=team, team_name=team_name)

    def forget_sessions(self, passwords=False):
        """After Anisette or Client Config changes: the next request signs in with them."""
        with self._lock:
            self._session.clear()
            if passwords:
                self._passwords.clear()

    def busy(self):
        return self._thread is not None and self._thread.is_alive()

    def sign_out(self):
        self.forget(self.page_state.mock_accounts()[1] if self.mock else accounts.default())

    def action(self, request):
        action = request.get("action")
        if action == "account.sign-in":
            return self.begin(
                request.get("email"), request.get("password"),
                team_id=self.team_id, choose_team=self.choose_team,
            )
        if action == "account.answer":
            return self.answer(request.get("answer"))
        if action == "account.choose-team":
            return self.answer(request.get("team_id"))
        if action == "account.sign-out":
            self.sign_out()
            return True
        if action == "account.use":
            return self.use(request.get("email"))
        if action == "account.forget":
            return self.forget(request.get("email"))
        return False

    def close(self):
        with self._lock:
            if self._answer_event is not None:
                self._answer_event.set()
