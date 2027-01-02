# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
# Parts follow BariStore's app.py (MIT, see THIRD_PARTY_NOTICES.md).
"""Installs, refreshes and removes apps, one job at a time, and tells the
page how far each one is. The device link and the Apple sign-in are reused
between jobs."""

import hashlib
import json
import os
import re
import threading
import time
import traceback

from . import accounts, anisette_settings, backups, catalog, client_config, crashes, customize, der, errors, handover, history
from . import install_ops as ops, location, maps, mobile_data, more, other, routes, sources, state, uploads
from .apple import portal as portal_mod
from .device import lockdown, services, session as session_mod
from .log import line as log, secret_context
from .pairing import flow, imported
from .sign import bundle, p12

DEVMODE_OFF = "Developer Mode is off. Turn it on in Settings › Privacy & Security › Developer Mode, then try again."


helped = errors.helped


class JobError(Exception):
    """The end of a job, in words for the page."""


def _bounded(f, secs, why):
    out = {}

    def run():
        try:
            out["value"] = f()
        except BaseException as e:
            out["error"] = e

    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(secs)
    if t.is_alive():
        raise JobError(why)
    if "error" in out:
        raise out["error"]
    return out.get("value")


class Job:
    def __init__(self, session, apple, team, udid, device_name):
        self.session, self.apple, self.team = session, apple, team
        self.udid, self.device_name = udid, device_name
        self.shared = [None]
        self.first = False
        self.on_device = None       # its apps, when Pause to switch VPNs asked for them


STEPS = ("download", "sign", "install", "handover")


class Jobs(more.MoreJobs):
    def __init__(self, page_state, signin, mock=False):
        self.page_state, self.signin, self.mock = page_state, signin, mock
        self.lock = threading.RLock()
        try:
            uploads.clean({os.path.basename(e.ipa_path) for e in ops.installed()}
                          | {t[0] for e in ops.installed() for t in e.options.tweaks})
        except ops.InstallError:
            pass
        self.session = None
        self.session_lock = threading.Lock()
        self._thread = None
        self._answer = None
        self._answer_event = None
        self._cancel = threading.Event()
        self._loading = set()
        self.pause_vpn = False
        self.spoofer = location.Spoofer()
        other.clean()
        self._logs = self._logs_session = None

    # --- what the page sees ----------------------------------------------------------

    def _set(self, **changes):
        self.page_state.update_job(**changes)

    def step(self, text, stage=None):
        changes = {"message": text}
        if stage:
            changes["stage"] = stage
        self._set(**changes)
        log("job: " + text)

    def progress(self, text, pct, stage=None):
        changes = {"message": text, "progress": max(0, min(100, int(pct)))}
        if stage:
            changes["stage"] = stage
        self._set(**changes)

    def ask(self, title, message, options, until=None, field=False):
        """A question on the page; the answer, or None when cancelled. With
        `until`, it also ends once that is true; with `field`, a code can be typed."""
        event = threading.Event()
        with self.lock:
            self._answer, self._answer_event = None, event
        self._set(question={"title": str(title), "message": str(message), "options": [str(o) for o in options],
                            "field": field})
        while not event.wait(0.5):
            if self._cancel.is_set() or (until is not None and until()):
                break
        with self.lock:
            answer, self._answer_event = self._answer, None
        self._set(question=None)
        return answer

    def cancelled(self):
        return self._cancel.is_set()

    def in_job(self):
        """Whether a job's own thread asks, so the page can be asked."""
        return threading.current_thread() is self._thread

    def answer(self, value):
        with self.lock:
            if self._answer_event is None:
                return False
            self._answer = value if isinstance(value, str) else None
            self._answer_event.set()
            return True

    def asker(self):
        return lambda title, message, options: self.ask(title, message, options)

    def busy(self):
        return self._thread is not None and self._thread.is_alive()

    # --- running a job -----------------------------------------------------------------

    def _mock(self, name, bundle_id):
        """--mock: the same steps with nothing sent anywhere."""
        def work():
            for stage, words in (("connect", "Connecting to this iPhone"), ("download", "Downloading"),
                                 ("sign", "Signing"), ("install", "Installing"), ("handover", "Finishing")):
                for pct in range(0, 101, 20):
                    if self._cancel.is_set():
                        raise JobError("Stopped.")
                    self.progress("%s %d%%" % (words, pct) if stage in ("download", "install") else words,
                                  pct, stage)
                    time.sleep(0.15)
            if bundle_id:
                entries = [e for e in ops.installed() if e.bundle_id != bundle_id]
                entries.append(ops.Installed(bundle_id=bundle_id, original_id=bundle_id, name=name,
                                             version="1.0", expires=int(time.time()) + 6 * 86400,
                                             installed_at=int(time.time())))
                ops.save_installed(entries)
                self.page_state.set_last_install({"name": name, "bundle_id": bundle_id,
                                                  "first": len(entries) == 1})
            return "%s is installed. It signs in with your Apple ID when you open it." % name if bundle_id \
                else "Done."
        return work

    def start(self, kind, title, work, app=None):
        if self.busy():
            return False
        if self.mock:
            name = (app or {}).get("name", "")
            work = self._mock(name, "mock." + (app or {}).get("key", "") + ".TEAMID" if kind == "install" else "")
        self._cancel.clear()
        self.page_state.start_job(kind, title, app or {})
        name = (app or {}).get("name", "") or title

        def run():
            started = time.monotonic()
            try:
                result = work()
                self.page_state.end_job(True, result or "Done.")
                history.add(kind, name, True, result or "Done.", (app or {}).get("again"))
                log("job: %s done in %.1f s" % (title, time.monotonic() - started))
            except (JobError, ops.InstallError, portal_mod.PortalError, services.ServiceError,
                    session_mod.OpenError, handover.HandoverError, RuntimeError) as e:
                log("job: %s failed: %s" % (title, e))
                self.page_state.end_job(False, self._words(e))
                if not self._cancel.is_set():
                    history.add(kind, name, False, self._words(e), (app or {}).get("again"))
            except Exception as e:
                log("job: %s failed: %s\n%s" % (title, e, traceback.format_exc()))
                self.page_state.end_job(False, "Something went wrong: %s" % e)

        self._thread = threading.Thread(target=run, daemon=True, name="job")
        self._thread.start()
        return True

    def cancel(self):
        self._cancel.set()
        with self.lock:
            if self._answer_event is not None:
                self._answer_event.set()

    @staticmethod
    def _words(e):
        text = helped(str(e).strip() or type(e).__name__)
        return text[0].upper() + text[1:] if text else "It stopped."

    # --- the device and the Apple ID ---------------------------------------------------

    def device(self):
        with self.session_lock:
            s = self.session
            if s is not None:
                try:
                    dm = _bounded(lambda: services.developer_mode(s), 10, "no answer")
                    self.page_state.set_developer_mode(dm)
                    return s
                except Exception:
                    log("device: the old link doesn't answer; opening a new one")
                    s.close()
                    self.session = None
            if not imported.paired():
                raise JobError("This iPhone isn't paired yet. Pair it first.")

            def searching(pct):
                self.progress(session_mod.SEARCHING % pct, pct)

            def connect(airplane=False):
                return session_mod.open_session(searching, airplane,
                                                lambda f: _bounded(f, 45, session_mod.NO_ANSWER))

            if mobile_data.needed():
                s = mobile_data.connect(self, connect)
            else:
                s = connect()
            try:
                dm = services.developer_mode(s)
            except Exception:
                dm = None
            self.page_state.set_developer_mode(dm)
            name = s.properties.get("DeviceName")
            state.update_settings({"udid": s.udid, "device_name": name if isinstance(name, str) else ""})
            self.session = s
            return s

    def close(self):
        self.spoofer.stop(3)
        self.do_logs_stop(None)
        self.cancel()
        with self.session_lock:
            if self.session is not None:
                self.session.close()
                self.session = None

    def close_session(self):
        with self.session_lock:
            if self.session is not None:
                self.session.close()
                self.session = None

    def job(self, email="", pause=True):
        """The device and an Apple ID's session: `email`'s, else the checked one's."""
        self.step("Connecting to this iPhone", "connect")
        s = self.device()
        if self.page_state.developer_mode() is False:
            raise JobError(DEVMODE_OFF)
        on_device = None
        if pause and self.paused():
            on_device = ops.device_ids(s)
            self.switch_vpn("Switch VPNs", "Turn on the VPN that reaches Apple now.")
        self.step("Checking your Apple ID", "connect")
        if email and email not in accounts.emails():
            raise JobError("Sign in with %s first: it signed this app." % email)
        try:
            gs, account, team = self.signin.session(email or None)
        except Exception as e:
            log("job: no Apple session: %s" % e)
            if "Client Config changed" in str(e):
                raise JobError("Client Config changed. Sign in again with Add Apple ID.")
            raise JobError("Sign in with your Apple ID first.")
        settings = state.settings()
        udid = s.udid or settings.get("udid", "")
        if not udid:
            raise JobError("This iPhone's ID is unknown. Pair it again.")
        job = Job(s, (gs, account), team, udid, settings.get("device_name") or "iPhone")
        job.on_device = on_device
        return job

    def ensure_shared(self, job):
        if job.shared[0] is None:
            job.shared[0] = ops.shared(portal_mod.Portal(job.apple[0], job.apple[1]), job.team.id, job.udid,
                                       job.device_name, job.session, self.asker(), job.on_device)

    # --- installing -------------------------------------------------------------------

    def install_app(self, key, sign_in=True, options=None):
        app = catalog.find(key)
        if app is None:
            raise JobError("altpair doesn't know that app.")

        def work():
            job = self.job()
            self.step("Finding %s's newest build" % app["name"], "download")
            release = catalog.latest(app)
            path = catalog.download(app["key"], release, self.downloading())
            entry = ops.Installed(original_id=app["bundle_id"], name=app["name"], version=release["version"],
                                  source_url=release["url"], ipa_path=path, store_key=app["key"],
                                  channel="nightly" if "nightly" in app["key"] else "",
                                  options=self.options(options, sign_in, app.get("copy", "")))
            return self.sign_and_install(job, path, entry)

        return self.start("install", "Installing %s" % app["name"], work,
                          {"key": app["key"], "name": app["name"], "again": [app["key"]]})

    def install_url(self, url, sign_in=True, options=None):
        if not isinstance(url, str) or not url.startswith("https://") or len(url) > 2048:
            raise JobError("Paste a link that starts with https://.")

        def work():
            job = self.job()
            self.step("Downloading the IPA", "download")
            release = {"version": "", "url": url, "sha256": ""}
            path = catalog.download("custom", release, self.downloading())
            info = bundle.peek(path)
            entry = ops.Installed(original_id=info.id, name=info.name, version=info.version, ipa_path=path,
                                  source_url=url, options=self.options(options, sign_in))
            return self.sign_and_install(job, path, entry)

        return self.start("install", "Installing an IPA", work, {"key": "custom", "name": "IPA"})

    def install_file(self, path, sign_in=True, options=None, shown=""):
        """An IPA already on the iPhone (from the command line)."""
        def work():
            job = self.job()
            info = bundle.peek(path)
            entry = ops.Installed(original_id=info.id, name=info.name, version=info.version, ipa_path=path,
                                  options=self.options(options, sign_in))
            return self.sign_and_install(job, path, entry)

        shown = shown or os.path.basename(path)
        return self.start("install", "Installing %s" % shown, work, {"key": "custom", "name": shown})

    def install_upload(self, name, shown, sign_in=True, options=None):
        """An IPA chosen on the page."""
        path = uploads.path(name, "ipa")
        if path is None:
            raise JobError("That file is gone. Choose it again.")
        return self.install_file(path, sign_in, options, shown)

    def update(self, bundle_id, sign_in=True):
        """A source's newer version, signed by the Apple ID that signed the app."""
        e = self.entry(bundle_id)
        return self.install_from_source(e.origin, e.original_id, "", sign_in, e.update_options(), e.apple_id)

    def install_from_source(self, link, bundle_id, version="", sign_in=True, options=None, apple_id=""):
        work = self.source_work(link, bundle_id, version, sign_in, options, apple_id)
        name = sources.find(link, bundle_id)["name"]
        return self.start("install", "Installing %s" % name, work,
                          {"key": "custom", "name": name, "again": [link, bundle_id]})

    def source_work(self, link, bundle_id, version="", sign_in=True, options=None, apple_id=""):
        app = sources.find(link, bundle_id)
        if app is None:
            raise JobError("That app isn't in the source any more.")
        release = next((v for v in app["versions"] if v["version"] == version), sources.best(app))
        if not sources.runs(release) and not (options or {}).get("changes", {}).get("minimum_os"):
            raise JobError("%s %s needs iOS %s or later." % (app["name"], release["version"], release["min_ios"])
                           if release["min_ios"] else "%s %s doesn't run on this iOS." % (app["name"], release["version"]))

        def work():
            job = self.job(apple_id)
            self.step("Downloading %s" % app["name"], "download")
            # A file name of its own, so the apps of a source don't replace each other.
            key = "source" + hashlib.sha256((link + bundle_id).encode()).hexdigest()[:12]
            path = catalog.download(key, release, self.downloading())
            self.review(app, release, path)
            entry = ops.Installed(original_id=bundle.peek(path).id, name=app["name"], version=release["version"],
                                  source_url=release["url"], ipa_path=path, origin=link,
                                  options=self.options(options, sign_in))
            return self.sign_and_install(job, path, entry)

        return work

    def review(self, app, release, path):
        """Before You Install: whether it's the file its source describes, and what
        it may use. Only asks when something is new."""
        if not more.flag("review"):
            return
        try:
            found = customize.inspect(path, True)
        except Exception as e:
            log("review: %s" % e)
            return
        warnings = []
        if found["bundle_id"].lower() != app["bundle_id"].lower():
            warnings.append("The source says this is %s, but the file is %s." % (app["bundle_id"], found["bundle_id"]))
        if release["version"] not in (found["version"], found["build"]) and (
                sources.newer(release["version"], found["version"]) or sources.newer(found["version"], release["version"])):
            warnings.append("The source says version %s, but the file is version %s." % (release["version"], found["version"]))
        if release.get("size") and release["size"] != os.path.getsize(path):
            warnings.append("The source says another size for the file.")
        seen = state.settings().get("reviewed")
        seen = seen if isinstance(seen, dict) else {}
        asks = sorted(found["privacy"])
        known = seen.get(app["bundle_id"])
        new = [a for a in asks if a not in (known or [])]
        if not warnings and known is not None and not new:
            return
        text = warnings + (["It can ask for: %s." % ", ".join(new)] if new else ["It asks for nothing."] if not asks else [])
        go = "Install Anyway" if warnings else "Continue"
        if self.ask("Before You Install", " ".join(text), [go, "Cancel"]) != go:
            raise JobError("Stopped.")
        state.update_settings({"reviewed": dict(list(seen.items())[-200:], **{app["bundle_id"]: asks})})

    def switch_vpn(self, title, message):
        if self.ask(title, message, ["Continue", "Cancel"]) != "Continue":
            raise JobError("Stopped.")

    def paused(self):
        """Pause to switch VPNs, or --pause-vpn."""
        return self.pause_vpn or more.flag("pause_vpn")

    def install_with_certificate(self, name, shown, p12_name, profile_name, password, options=None):
        """Signed with the user's own certificate. Its files and password are only kept
        until this ends."""
        files = [uploads.path(name, "ipa"), uploads.path(p12_name, "p12"), uploads.path(profile_name, "profile")]
        if None in files:
            raise JobError("Choose the app, the certificate and its profile.")
        chosen = self.options(options, False)

        def work():
            try:
                self.step("Connecting to this iPhone", "connect")
                session = self.device()
                with open(files[1], "rb") as f, open(files[2], "rb") as g:
                    own = ops.OwnCertificate(f.read(), password, g.read(),
                                             session.udid or state.settings().get("udid", ""))
                prepared = ops.sign_with_certificate(own, files[0], chosen, lambda t: self.step(t, "sign"),
                                                     lambda t, p: self.progress(t, p, "sign"))
                info = bundle.peek(files[0])
                entry = ops.Installed(original_id=info.id, name=chosen.name or info.name, version=prepared.version,
                                      ipa_path=files[0], bundle_id=prepared.main_id, kind=prepared.kind,
                                      ids=prepared.ids, team=own.team, expires=prepared.expires, signer=own.name,
                                      options=chosen, jit_requests=prepared.requests, jit_read=True)
                self.step("Sending to this iPhone", "install")
                ops.install_signed(session, prepared.path, entry, self.sending)
                return " ".join(["%s is installed, signed by %s." % (entry.name, own.name)] + prepared.notes)
            finally:
                uploads.remove(p12_name)
                uploads.remove(profile_name)

        return self.start("install", "Installing %s" % shown, work, {"key": "custom", "name": shown})

    @staticmethod
    def options(chosen, sign_in, copy=""):
        """The page's choices as Options. Extensions share the app's App ID unless
        that is turned off: a free Apple ID gets 10 a week."""
        d = dict(chosen or {})
        d.update(sign_in=bool(sign_in) and not copy, copy=copy)
        d.setdefault("main_profile", True)
        return ops.Options.of(d)

    def sending(self, stage, pct):
        word = "Sending" if stage == "Sending" else "Installing"
        self.progress("%s %d%%" % (word, pct), pct, "install")

    def downloading(self):
        def show(done, total):
            pct = done * 100 // total if total else 0
            mb = lambda n: n / 1e6
            text = ("Downloading %.0f of %.0f MB" % (mb(done), mb(total))) if total else \
                ("Downloading %.0f MB" % mb(done))
            self.progress(text, pct, "download")
        return show

    def sign_and_install(self, job, ipa, entry):
        opts, previous = entry.options, None
        sign_in = opts.sign_in
        old = next((e for e in ops.installed() if e.original_id == entry.original_id
                    and e.team == job.team.id and not e.signer
                    and e.options.identifier == opts.identifier), None)
        if old is not None:
            previous = (old.bundle_id, dict(old.ids))
        self.step("Signing", "sign")
        ctx = ops.Context(job.apple[0], job.apple[1], job.team, job.udid, job.device_name, job.session,
                          self.asker(), ops.Reuse(), previous)
        paid = {c[0] for c in more.CAPABILITIES if c[3]}
        ctx.capabilities = [c for c in more.options()["capabilities"] if not (c in paid and job.team.free)]
        if job.on_device is not None:
            self.ensure_shared(job)
        prepared = ops.prepare_and_sign(ctx, job.shared, ipa, opts,
                                        lambda t: self.step(t, "sign"),
                                        lambda t, p: self.progress(t, p, "sign"))
        entry.version = entry.version or prepared.version
        entry.bundle_id, entry.kind, entry.cert_serial = prepared.main_id, prepared.kind, prepared.cert_serial
        entry.ids, entry.increased_memory = prepared.ids, prepared.increased_memory
        entry.team, entry.expires, entry.signer = job.team.id, prepared.expires, ""
        entry.apple_id = job.apple[1].email
        entry.jit_requests, entry.jit_read = prepared.requests, True
        entry.custom_icon = opts.icon
        entry.name = opts.name or entry.name

        gives = sign_in and prepared.takes_sign_in and handover.taker(prepared.main_id)[0] is not None
        person = {}
        if gives:
            try:
                person = portal_mod.Portal(job.apple[0], job.apple[1]).person()
            except Exception as e:
                log("install: Apple didn't say who the Apple ID belongs to: %s" % e)

        def given(password):
            return handover.gather(prepared.main_id, job.apple[0], job.apple[1], job.team,
                                   job.shared[0].cert if job.shared[0] else None, password, person)

        if job.on_device is not None:
            self.switch_vpn("Switch back", "Everything from Apple is here. Turn on LocalDevVPN or the AltLoad tunnel again.")
            with self.session_lock:
                if self.session is not None:
                    self.session.close()
                    self.session = None
            job.session = self.device()
        self.step("Sending to this iPhone", "install")
        was_off = old is not None and old.deactivated
        entry.note, entry.deactivated = old.note if old else entry.note, False
        ops.install_signed(job.session, prepared.path, entry, self.sending, prepared.profiles)
        notes = list(prepared.notes)
        record = imported.for_apps(job.udid)
        if record and ops.reads_pairing_file(entry.kind):
            self.step("Giving %s the pairing file" % entry.name, "handover")
            try:
                ops.place_pairing_file(job.session, prepared.main_id, entry.kind, record)
                notes.append("It has this iPhone's pairing file.")
            except Exception as e:
                log("install: pairing file not placed: %s" % e)
        if gives:
            password = self.signin.password(job.apple[1].email)
            if password or prepared.takes_sign_in == "token":
                self.step("Signing %s in with your Apple ID" % entry.name, "handover")
                try:
                    handover.hand_over(job.session, prepared.main_id, given(password))
                    notes.append("It is signed in with your Apple ID when you open it.")
                except Exception as e:
                    log("install: sign-in not handed over: %s" % e)
                    notes.append("Your Apple ID couldn't be given to it, so sign in there yourself.")
                finally:
                    password = ""
            else:
                notes.append("Sign in to it yourself: altpair only has your password right after you sign in.")
        if was_off:
            said = self.put_back(entry.bundle_id, job.session)
            notes += [said] if said else []
        if more.flag("open_after"):
            try:
                self._open(entry)
            except Exception as e:
                log("install: not opened: %s" % e)
                notes.append("It couldn't be opened by itself.")
        first = len(ops.installed()) <= 1
        self.page_state.set_last_install({"name": entry.name, "bundle_id": entry.bundle_id, "first": first})
        return " ".join(["%s is installed." % entry.name] + notes)

    # --- My Apps ------------------------------------------------------------------------

    def refresh(self, bundle_id=""):
        def work():
            entries = [e for e in ops.installed() if not e.signer and not e.deactivated]
            if bundle_id:
                entries = [e for e in entries if e.bundle_id == bundle_id]
            entries.sort(key=lambda e: e.expires)
            self.page_state.set_job_apps([(e.bundle_id, e.name) for e in entries])
            if not entries:
                return "No apps to refresh."
            chosen = accounts.default()
            groups = {}
            for e in entries:
                groups.setdefault(e.apple_id or chosen, []).append(e)
            done, failed = [], []
            for email, group in groups.items():
                try:
                    self._refresh_with(email, group, done, failed)
                except Exception as err:
                    if len(groups) == 1 or self._cancel.is_set():
                        raise
                    for e in group:
                        self.page_state.set_job_app(e.bundle_id, "failed")
                        failed.append("%s: %s" % (e.name, err))
            text = "Refreshed: %s." % ", ".join(done) if done else ""
            if failed:
                raise JobError((text + " Not refreshed: " + "; ".join(failed)).strip())
            return text or "Nothing needed refreshing."

        return self.start("refresh", "Refreshing apps", work)

    def _refresh_with(self, email, entries, done, failed):
        """Refreshes the apps one Apple ID signed."""
        job = self.job(email, False)
        self.step("Checking the certificate and App IDs", "sign")
        self.ensure_shared(job)
        sh = job.shared[0]
        on_device = sh.on_device
        if on_device:
            gone = [e for e in entries if e.bundle_id not in on_device]
            if gone:
                ops.save_installed([e for e in ops.installed() if e.bundle_id in on_device or e.deactivated])
                for e in gone:
                    self.page_state.set_job_app(e.bundle_id, "gone")
                entries = [e for e in entries if e.bundle_id in on_device]
        results = ops.refresh_profiles(portal_mod.Portal(job.apple[0], job.apple[1]), job.team.id,
                                       job.session, entries, sh, lambda t: self.step(t, "sign"))
        saved = ops.installed()
        slow = []
        for e, r in zip(entries, results):
            if r[0] == "ok":
                for s in saved:
                    if s.bundle_id == e.bundle_id:
                        s.expires = r[1] or s.expires
                        s.cert_serial = r[2]
                        s.apple_id = job.apple[1].email
                done.append(e.name)
                self.page_state.set_job_app(e.bundle_id, "done")
            else:
                slow.append(e)
        ops.save_installed(saved)
        for e in slow:
            if self._cancel.is_set():
                raise JobError("Stopped.")
            old = e.bundle_id
            self.page_state.set_job_app(old, "working")
            try:
                if not os.path.isfile(e.ipa_path):
                    raise JobError("its IPA is gone; install it again")
                e.options = e.signing_options()
                self.sign_and_install(job, e.ipa_path, e)
                done.append(e.name)
                self.page_state.set_job_app(old, "done")
            except Exception as err:
                self.page_state.set_job_app(old, "failed")
                failed.append("%s: %s" % (e.name, err))

    export_path = staticmethod(lambda name: _export_path(name))

    def remove(self, bundle_id):
        def work():
            entries = ops.installed()
            e = next((x for x in entries if x.bundle_id == bundle_id), None)
            if e is None:
                raise JobError("altpair didn't install that app.")
            if e.deactivated:
                uploads.remove_file(self._saved_data(bundle_id))
            else:
                s = self.device()
                self.step("Removing %s" % e.name)
                services.uninstall(s, bundle_id)
            ops.save_installed([x for x in entries if x.bundle_id != bundle_id])
            return "%s is removed. Its App IDs stay reserved until they expire." % e.name

        return self.start("remove", "Removing an app", work)

    # --- JIT, app data ------------------------------------------------------------------

    def entry(self, bundle_id):
        found = next((e for e in ops.installed() if e.bundle_id == bundle_id), None)
        if found is None:
            raise JobError("altpair didn't install that app.")
        return found

    def with_disk_image(self):
        """The device, with the developer disk image JIT and Location need."""
        from .device import jit
        self.step("Connecting to this iPhone", "connect")
        session = self.device()
        if self.page_state.developer_mode() is False:
            raise JobError(DEVMODE_OFF)
        if jit.ensure_ddi(session, catalog.client(), self.step):
            # Its services are only listed for a new connection.
            with self.session_lock:
                session.close()
                self.session = None
            session = self.device()
        return session

    # --- Another iPhone -----------------------------------------------------------------

    def show_others(self):
        self.page_state.set_list("others", other.devices())
        return True

    def pair_other(self, where):
        where = self._other(other.address, where)

        def work():
            def tell(kind, value):
                if kind == "waiting":
                    self.step("Waiting for the other iPhone…")
                elif kind == "code":
                    self._set(message="Enter this code on the other iPhone: %s %s" % (value[0][:3], value[0][3:]))
                elif kind == "wrong":
                    self.step("That code was wrong. Tap Pair with AltLoad on it again.")
            try:
                found = other.pair(where, tell, self._cancel)
            except (flow.Failed, other.OtherError) as e:
                raise JobError(str(e)) from e
            self.show_others()
            return "%s is paired." % found.name
        return self.start("other-pair", "Pair Another iPhone", work)

    @staticmethod
    def _other(call, *values):
        try:
            return call(*values)
        except other.OtherError as e:
            raise JobError(str(e)) from e

    def install_other(self, request):
        """Installs an app on a paired iPhone, signed with its owner's Apple ID."""
        device = other.find(request["id"])
        if device is None:
            raise JobError("Pair the other iPhone first.")
        where = self._other(other.address, request["address"])
        port = int(request["port"]) if request["port"].isdigit() and 0 < int(request["port"]) < 65536 else 0
        email, password = request["email"].strip().lower(), request["password"]
        if not email or not password:
            raise JobError("Enter your Apple ID and password.")
        app = None if request["file"] else catalog.find(request["key"])
        upload = uploads.path(request["file"], "ipa") if request["file"] else None
        if app is None and upload is None:
            raise JobError("Choose the app to install.")
        name = app["name"] if app else request["name"]
        opts = self.options(request.get("options"), True, app.get("copy", "") if app else "")

        def work():
            try:
                self.step("Connecting to the other iPhone", "connect")
                session = other.connect(device, where, port)
            except other.OtherError as e:
                raise JobError(str(e)) from e
            try:
                if services.developer_mode(session) is False:
                    raise JobError("Turn on Developer Mode on the other iPhone first: Settings › Privacy & Security › "
                                   "Developer Mode.")
                if app:
                    self.step("Finding %s's newest build" % name, "download")
                    ipa = catalog.download(app["key"], catalog.latest(app), self.downloading())
                else:
                    ipa = upload
                with secret_context(password):
                    if email in accounts.emails():
                        # Your own Apple ID: its session stays on this iPhone.
                        opts.sign_in = False
                        gs, account, team = self.signin.session(email)
                        return self._install_there(device, session, (gs, account), team, ipa, opts, "")
                    with other.guest(email):
                        gs, account, team = self._guest_session(email, password)
                        return self._install_there(device, session, (gs, account), team, ipa, opts, password)
            finally:
                session.close()
        return self.start("other", "Installing %s" % name, work, {"name": name})

    def _guest_session(self, email, password):
        from .apple import gsa
        from .http import Client

        def ask(prompt):
            given = self.ask("Code from Apple", prompt.message, [label for _, label in prompt.options], field=True)
            if given is None:
                raise JobError("Stopped.")
            return next((value for value, label in prompt.options if label == given), given)
        self.step("Signing in to Apple", "connect")
        try:
            gs, account = gsa.login(email, password, ask, lambda text: self.step(text), Client(timeout=30, fresh=True))
        except JobError:
            raise
        except gsa.ServiceRefused as e:
            raise JobError("Apple is busy. Wait about 10 minutes and try again.") from e
        except RuntimeError as e:
            raise JobError("Couldn't sign in. %s" % e) from e
        teams = portal_mod.Portal(gs, account).teams()
        if not teams:
            raise JobError("No developer team is available.")
        team = teams[0]
        if len(teams) > 1:
            picked = self.ask("Developer Team", "Choose a team for signing.", [t.name for t in teams])
            team = next((t for t in teams if t.name == picked), None)
            if team is None:
                raise JobError("Stopped.")
        return gs, account, team

    def _install_there(self, device, session, apple, team, ipa, opts, password):
        udid = session.udid
        if not udid:
            raise JobError("The other iPhone didn't say its ID. Pair it again.")
        self.step("Signing", "sign")
        holder = [None]
        ctx = ops.Context(apple[0], apple[1], team, udid, device.name, session, self.asker(), ops.Reuse())
        prepared = ops.prepare_and_sign(ctx, holder, ipa, opts, lambda t: self.step(t, "sign"),
                                        lambda t, p: self.progress(t, p, "sign"))
        self.step("Sending to the other iPhone", "install")
        try:
            for profile in prepared.profiles:
                services.install_profile(session, profile)
            services.install(session, prepared.path, self.sending)
        finally:
            uploads.remove_file(prepared.path)
        notes = []
        if ops.reads_pairing_file(prepared.kind):
            self.step("Giving the app its pairing file", "handover")
            try:
                xml = device.record.remote_only_xml()
                ops.place_pairing_file(session, prepared.main_id, prepared.kind, imported.ForApps(xml, xml))
            except Exception as e:
                log("other: pairing file not placed: %s" % e)
                notes.append("It didn't get its pairing file.")
        taker = handover.taker(prepared.main_id) if prepared.takes_sign_in else None
        if password and taker and taker[0] is not None:
            try:
                person = portal_mod.Portal(*apple).person()
                handover.hand_over(session, prepared.main_id, handover.gather(
                    prepared.main_id, apple[0], apple[1], team, holder[0].cert if holder[0] else None, password, person))
            except Exception as e:
                log("other: sign-in not handed over: %s" % e)
                notes.append("Sign in there yourself.")
        other.forget(device.id)
        self.show_others()
        return " ".join(["Installed on %s." % device.name] + notes + prepared.notes + [
            "On that iPhone, trust the Apple ID in Settings › General › VPN & Device Management, then open the app. "
            "altpair kept nothing of theirs."])

    # --- Location -----------------------------------------------------------------------

    def simulate(self, place, then=None):
        """Simulates a place, or moves there. `then` runs once it is simulated."""
        if self.spoofer.running():
            self.spoofer.move(place)
            if then:
                then()
            return True
        if self.mock:
            self.spoofer.start(_NoLocation(), place)
            if then:
                then()
            return True

        def work():
            from .device import dvt, jit
            try:
                session = self.with_disk_image()
                self.step("Opening location simulation")
                own = session_mod.Session(flow.load_record(), session.where)
                try:
                    link = dvt.Location(own)
                except BaseException:
                    own.close()
                    raise
                self.spoofer.start(_OwnTunnel(link, own), place)
            except (jit.JitError, dvt.DvtError, OSError) as e:
                raise JobError("Couldn't simulate the location. %s" % e) from e
            if then:
                then()
            return "Every app sees the pin."
        return self.start("location", "Simulating location", work)

    def drive(self, speed, end):
        route = self.spoofer.route
        if route is None:
            raise JobError("Open or plan a route first.")
        return self.simulate(route.points[0], lambda: self.spoofer.drive(speed, end))

    def show_route(self):
        r = self.spoofer.route
        self.page_state.set_list("route", {"points": r.drawn(), "length": r.length} if r else None)

    def plan_route(self, stops, on_foot):
        def work():
            places = [routes.point(*p) for p in stops]
            if None in places or len(places) < 2:
                raise JobError("There's no route between those places.")
            self.spoofer.use(maps.plan(places, on_foot))
            r = self.spoofer.route
            return {"points": r.drawn(), "length": r.length, "on_foot": on_foot}
        return self.load("route", work)

    def open_route(self, data):
        self.spoofer.use(routes.read(data))
        self.show_route()

    def search_places(self, words):
        return self.load("places-found", lambda: {"words": words, "places": maps.search(words)})

    def show_places(self):
        self.page_state.set_list("places", location.places())
        return True

    def enable_jit(self, bundle_id, folder=""):
        """Opens an app with JIT; with `folder`, the app LiveContainer keeps there."""
        from .device import jit, jsjit
        listed = (self.page_state.lists().get("jit") or {}).get("items") or {}
        e = next((e for e in ops.installed() if e.bundle_id == bundle_id), None)
        if e is None:
            found = next((a for a in listed.get("apps", ()) if a["bundle_id"] == bundle_id), None)
            if found is None:
                raise JobError("That app isn't on this iPhone.")
            e = ops.Installed(bundle_id=bundle_id, original_id=bundle_id, name=found["name"])
        name, arguments = e.name, ()
        if folder:
            inside = next((a for a in listed.get("contained", ()) if (a["host"], a["folder"]) == (bundle_id, folder)), None)
            if inside is None:
                raise JobError("That app isn't in LiveContainer.")
            name, arguments = inside["name"], ("-selected", folder)
        if any(a["bundle_id"] == bundle_id for a in jit.active()):
            raise JobError("altpair is still with %s. Stop that session in JIT first." % e.name)

        def work():
            try:
                session = self.with_disk_image()
                script = jit.choose(e.name, e.original_id, e.jit_requests, session.properties,
                                    jit.chosen(bundle_id), e.jit_read)

                def another():
                    return session_mod.Session(flow.load_record(), session.where)

                recent = [i for i in more.options()["jit_recent"] if i != bundle_id]
                state.update_settings({"jit_recent": ([bundle_id] + recent)[:6]})
                text = jsjit.source(script)
                js = (script[len(jsjit.PREFIX):], text, jit.has_txm(session.properties)) if text else None
                return jit.enable(session, another, e.bundle_id, name, self.step, script, arguments, js)
            except jit.JitError as err:
                raise JobError(str(err)) from err

        return self.start("jit", "Opening %s with JIT" % name, work, {"name": name})

    def load_jit(self):
        """The apps on this iPhone, and those inside LiveContainer."""
        from .device import jit, jsjit

        def work():
            session = self.device()
            apps, contained, failed = [], [], False
            text = lambda a, k: a.get(k) if isinstance(a.get(k), str) else ""
            for a in services.installed_apps(session, ("Entitlements",)):
                i = text(a, "CFBundleIdentifier")
                if not i:
                    continue
                apps.append({"bundle_id": i, "name": text(a, "CFBundleDisplayName") or text(a, "CFBundleName") or i,
                             "debuggable": jit.debuggable(a), "script": jit.chosen(i)})
                if jit.debuggable(a) and i.lower().startswith(jit.SERVED_HOSTS):
                    try:
                        contained += [dict(c, host=i) for c in jit.contained_apps(session, i)]
                    except Exception as e:
                        failed = True
                        log("jit: couldn't read the apps in %s: %s" % (i, e))
            return {"apps": sorted(apps, key=lambda a: a["name"].casefold()), "contained": contained, "failed": failed,
                    "scripts": jsjit.listed()}

        return self.load("jit", work, {"failed": False, "scripts": jsjit.listed(), "apps": [
            {"bundle_id": "com.utmapp.UTM.TEAMID", "name": "UTM", "debuggable": True, "script": jit.chosen("com.utmapp.UTM.TEAMID")},
            {"bundle_id": "com.example.Store", "name": "Store App", "debuggable": False, "script": ""}],
            "contained": [{"host": "com.kdt.livecontainer.TEAMID", "folder": "Game.app", "name": "Game",
                           "bundle_id": "com.example.game"}]})

    def inspect(self, upload):
        """Customize: what is inside an IPA chosen on the page."""
        path = uploads.path(upload, "ipa")
        if path is None:
            raise JobError("That file is gone. Choose it again.")
        return self.load("contents", lambda: dict(customize.inspect(path), file=upload))

    def back_up(self, bundle_id):
        e = self.entry(bundle_id)

        def work():
            session = self.device()
            safe = re.sub(r"[^\w -]", "", e.name).strip() or "App"
            path = _export_path("%s %s.zip" % (safe, time.strftime("%Y-%m-%d %H.%M")))
            files, size = backups.save(session, e.bundle_id, e.name, path,
                                       lambda n, b: self.step("Saving %d files, %.0f MB" % (n, b / 1e6)),
                                       self._cancel.is_set)
            return "Saved to Files › a-Shell › altpair-exports › %s. It has %d files, %.0f MB." % (
                os.path.basename(path), files, size / 1e6)

        return self.start("backup", "Saving %s's data" % e.name, work, {"name": e.name})

    def restore(self, bundle_id, upload):
        e = self.entry(bundle_id)
        path = uploads.path(upload, "backup")
        if path is None:
            raise JobError("That file is gone. Choose it again.")

        def work():
            try:
                about = backups.about(path)
                if about["bundle_id"] != e.bundle_id and self.ask(
                        "Another app's backup", "This backup is from %s. Put it into %s?" % (
                            about.get("name") or about["bundle_id"], e.name), ["Put It In", "Cancel"]) != "Put It In":
                    raise JobError("Nothing was changed.")
                session = self.device()
                self.step("Putting the data back")
                backups.restore(session, e.bundle_id, path,
                                lambda n, total: self.progress("Putting back %d of %d files" % (n, total),
                                                               n * 100 // max(total, 1)))
                return "%s has its data back. Close it in the app switcher before you open it." % e.name
            finally:
                uploads.remove(upload)

        return self.start("backup", "Restoring %s's data" % e.name, work, {"name": e.name})

    # --- lists the page asks for --------------------------------------------------------

    def load(self, name, work, mock=None):
        """Gets a list for the page, next to whatever else runs."""
        with self.lock:
            if name in self._loading:
                return True
            self._loading.add(name)
        self.page_state.set_list(name, loading=True)

        def run():
            try:
                self.page_state.set_list(name, mock if self.mock and mock is not None else work())
            except Exception as e:
                log("list: %s: %s" % (name, e))
                self.page_state.set_list(name, error=self._words(e))
            finally:
                with self.lock:
                    self._loading.discard(name)

        threading.Thread(target=run, daemon=True, name="list-" + name).start()
        return True

    def portal(self):
        try:
            gs, account, team = self.signin.session()
        except Exception as e:
            raise JobError("Sign in with your Apple ID first.") from e
        return portal_mod.Portal(gs, account), team.id

    def load_app_ids(self):
        def work():
            portal, team = self.portal()
            used = [e.bundle_id for e in ops.installed()]
            return [{"id": a.id, "name": a.name, "identifier": a.identifier, "expires": a.expires,
                     "used": any(a.identifier == u or a.identifier.startswith(u + ".") for u in used)}
                    for a in sorted(portal.app_ids(team), key=lambda a: a.expires)]
        return self.load("app-ids", work, [
            {"id": "1", "name": "Delta", "identifier": "com.example.delta.TEAMID", "expires": int(time.time()) + 5 * 86400,
             "used": True},
            {"id": "2", "name": "Old app", "identifier": "com.example.old.TEAMID", "expires": int(time.time()) + 86400,
             "used": False}])

    def delete_app_id(self, app_id):
        def work():
            portal, team = self.portal()
            portal.delete_app_id(team, app_id)
            self.load_app_ids()
            return "Deleted. A free Apple ID only gets the place back when the App ID would have expired."
        return self.start("portal", "Deleting an App ID", work)

    def add_app_id(self, identifier, name):
        identifier = identifier.strip()
        if not re.fullmatch(r"[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+", identifier):
            raise JobError("An App ID looks like com.example.app: letters, digits, '-' and dots.")

        def work():
            portal, team = self.portal()
            portal.add_app_id(team, identifier, name.strip() or "altpair")
            self.load_app_ids()
            return "%s is registered." % identifier
        return self.start("portal", "Registering an App ID", work)

    def _app_id(self, portal, team, app_id):
        found = next((a for a in portal.app_ids(team) if a.id == app_id), None)
        if found is None:
            raise JobError("That App ID is gone.")
        return found

    def save_app_id_profile(self, app_id):
        def work():
            portal, team = self.portal()
            a = self._app_id(portal, team, app_id)
            return _export_profile(portal.profile(team, a), a.identifier)
        return self.start("portal", "Downloading a profile", work)

    def load_app_id_groups(self, app_id):
        """The team's app groups, and which of them an App ID has. Its profile says."""
        def work():
            portal, team = self.portal()
            a = self._app_id(portal, team, app_id)
            groups, has = portal.groups(team), []
            if a.features.get("APG3427HIY") is True:
                granted = bundle.profile_plist(portal.profile(team, a)).get("Entitlements") or {}
                has = granted.get(bundle.APP_GROUPS) or []
            return {"id": app_id, "groups": [dict(g, on=g["identifier"] in has) for g in groups]}
        return self.load("appid-groups", work, {"id": app_id, "groups": [
            {"id": "G1", "name": "altpair group", "identifier": "group.com.example.TEAMID", "on": True},
            {"id": "G2", "name": "Other group", "identifier": "group.com.other.TEAMID", "on": False}]})

    def set_app_id_groups(self, app_id, groups):
        def work():
            portal, team = self.portal()
            portal.set_groups(team, self._app_id(portal, team, app_id), groups)
            return "Saved. Refresh the app to use them."
        return self.start("portal", "Saving the app groups", work)

    def change_group(self, what, group_id="", identifier="", name=""):
        identifier = identifier.strip()
        if what == "add" and not re.fullmatch(r"group(\.[A-Za-z0-9-]+)+", identifier):
            raise JobError("An app group looks like group.com.example.app.")

        def work():
            portal, team = self.portal()
            if what == "add":
                portal.add_group(team, identifier, name.strip() or "altpair")
            elif what == "delete":
                portal.delete_group(team, group_id)
            else:
                found = next((g for g in portal.groups(team) if g["id"] == group_id), None)
                if found is None:
                    raise JobError("That app group is gone.")
                portal.rename_group(team, found, name)
            self.load_groups()
            return {"add": "Added.", "delete": "Deleted."}.get(what, "Renamed.")
        return self.start("portal", {"add": "Adding an app group", "delete": "Deleting an app group"}.get(
            what, "Renaming an app group"), work)

    def change_device(self, what, device_id="", udid="", name=""):
        udid = udid.strip()
        if what == "add" and not re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{8}-[0-9a-fA-F]{16}", udid):
            raise JobError("That isn't a UDID.")

        def work():
            portal, team = self.portal()
            if what == "add":
                portal.add_device(team, udid, name.strip() or "iPhone")
            else:
                found = next((d for d in portal.devices(team) if d["id"] == device_id), None)
                if found is None:
                    raise JobError("That device is gone.")
                if what == "remove":
                    portal.remove_device(team, found)
                else:
                    portal.rename_device(team, found, name.strip())
            self.load_devices()
            return {"add": "Registered.", "remove": "Removed."}.get(what, "Renamed.")
        return self.start("portal", {"add": "Registering a device", "remove": "Removing a device"}.get(
            what, "Renaming a device"), work)

    def _profiles(self):
        out = []
        for data in services.profiles(self.device()):
            try:
                out.append((bundle.profile_plist(data), data))
            except bundle.BundleError:
                continue
        return out

    def load_profiles(self):
        def work():
            used = [e.bundle_id for e in ops.installed()]
            out = []
            for p, _ in self._profiles():
                team, _, name = str((p.get("Entitlements") or {}).get("application-identifier") or "").partition(".")
                out.append({"uuid": str(p.get("UUID") or ""), "name": str(p.get("Name") or ""), "bundle_id": name,
                            "team": str(p.get("TeamName") or team), "expires": ops.unix(p.get("ExpirationDate")) or 0,
                            "used": any(name == u or name.startswith(u + ".") for u in used)})
            return sorted(out, key=lambda p: p["expires"])
        return self.load("profiles", work, [
            {"uuid": "11111111-2222-3333-4444-555555555555", "name": "iOS Team Provisioning Profile", "used": True,
             "bundle_id": "com.example.delta.TEAMID", "team": "Personal team", "expires": int(time.time()) + 5 * 86400}])

    def change_profile(self, what, uuid):
        """Saves a profile of this iPhone as a file, or deletes it."""
        def work():
            found = next(((p, d) for p, d in self._profiles() if p.get("UUID") == uuid), None)
            if found is None:
                raise JobError("That profile is gone.")
            if what == "save":
                name = str((found[0].get("Entitlements") or {}).get("application-identifier") or uuid)
                return _export_profile(found[1], name.partition(".")[2] or uuid)
            services.remove_profile(self.device(), uuid)
            self.load_profiles()
            return "Deleted."
        return self.start("portal", "Saving a profile" if what == "save" else "Deleting a profile", work)

    def load_devices(self):
        def work():
            portal, team = self.portal()
            return portal.devices(team)
        return self.load("devices", work, [{"id": "D1", "name": "iPhone", "udid": "00008150-000000000000001E"}])

    def load_groups(self):
        def work():
            portal, team = self.portal()
            return portal.groups(team)
        return self.load("groups", work, [
            {"id": "G1", "name": "altpair group", "identifier": "group.com.example.TEAMID"}])

    def load_crashes(self):
        return self.load("crashes", lambda: crashes.listing(self.device()), [
            {"file": "Delta-2027-01-01-101500.ips", "app": "Delta", "date": "2027-01-01-101500"},
            {"file": "Notes-2026-12-30-081200.ips", "app": "Notes", "date": "2026-12-30-081200"}])

    def load_crash(self, name):
        def work():
            text = crashes.read(self.device(), name)
            return dict(crashes.explain(text), file=name, text=text[:60000])

        def mock():
            text = '{"app_name":"Delta","app_version":"1.7"}\n' + json.dumps({
                "exception": {"type": "EXC_CRASH", "signal": "SIGABRT"},
                "termination": {"namespace": "DYLD", "reasons": ["Library not loaded: @rpath/Tweak.dylib"]}}, indent=1)
            return dict(crashes.explain(text), file=name, text=text)
        return self.load("crash", work, mock() if self.mock else None)

    def load_sources(self, again=True):
        def work():
            sources.load_all(again)
            return {"sources": sources.overview(), "updates": sources.updates(ops.installed())}
        return self.load("sources", work)

    def add_source(self, link):
        def work():
            sources.add(link)
            return {"sources": sources.overview(), "updates": sources.updates(ops.installed())}
        return self.load("sources", work)

    def open_source_app(self, link, bundle_id):
        return self.load("source-app", lambda: sources.details(link, bundle_id))

    def search_sources(self, link, words):
        return self.load("found", lambda: dict(sources.search(link, words), link=link, words=words))

    def check_servers(self):
        return self.load("anisette-status", anisette_settings.status, [
            {"name": "SideStore (New)", "address": "https://new.ani.sidestore.io", "ms": 180},
            {"name": "StikStore", "address": "https://ani3.stikstore.app", "ms": 320},
            {"name": "iloader", "address": "https://ani.iloader.app", "ms": None}])

    def ask_server_config(self):
        return self.load("server-config", anisette_settings.from_server, {
            "host": "ani.example.com", "clientInfo": "<Mac1,1> <Mac OS X;26.6;25F84>", "userAgent": "akd/1.0"})

    # --- Settings -----------------------------------------------------------------------

    def certificates(self):
        if self.mock:
            return [{"serial": "MOCK1", "name": "altpair", "expires": int(time.time()) + 300 * 86400,
                     "current": True}]
        gs, account, team = self.signin.session()
        return [c.json() for c in portal_mod.Portal(gs, account).certificate_list(team.id)]

    def revoke(self, serial):
        def work():
            gs, account, team = self.signin.session()
            portal_mod.Portal(gs, account).revoke(team.id, serial)
            return "Revoked. Apps signed with it stop opening until they're installed again."
        return self.start("certificate", "Revoking a certificate", work)

    def export_certificate(self):
        """Writes the signing certificate as a .p12 into a-Shell's Documents
        (visible in Files › a-Shell), with a new password shown once."""
        def work():
            gs, account, team = self.signin.session()
            self.step("Loading the signing certificate")
            cert = ops.certificate(portal_mod.Portal(gs, account), team.id, self.asker())
            password = ops.p12_password()
            data = p12.pkcs12(cert.der, cert.key, password, "altpair")
            path = _export_path("altpair-certificate.p12")
            state.write_private(path, data)
            return "Saved to Files › a-Shell › altpair-exports › altpair-certificate.p12. Its password: %s" \
                % password
        return self.start("certificate", "Exporting the certificate", work)

    def import_certificate(self, upload, password):
        """The signing certificate altpair exported on another device with this Apple
        ID. Nothing changes unless Apple lists it and it hasn't expired."""
        path = uploads.path(upload, "p12")
        if path is None:
            raise JobError("That file is gone. Choose it again.")

        def work():
            try:
                with secret_context(password):
                    with open(path, "rb") as f:
                        data = f.read()
                    cert, key = p12.open_pem(data) if path.endswith((".pem", ".key")) else p12.open_p12(data, password)
                    if cert and der.cert_info(cert).not_after < time.time():
                        raise JobError("That certificate has expired. Nothing was changed.")
                    try:
                        gs, account, team = self.signin.session()
                    except Exception as e:
                        raise JobError("Sign in with your Apple ID first.") from e
                    self.step("Asking Apple about the certificate")
                    portal = portal_mod.Portal(gs, account)
                    portal.adopt(team.id, cert, key) if cert else portal.adopt_key(team.id, key)
                return "Imported. altpair signs with this certificate for %s." % account.email
            except p12.P12Error as e:
                raise JobError(str(e)) from e
            finally:
                uploads.remove(upload)

        return self.start("certificate", "Importing the certificate", work)

    def export_config(self):
        path = _export_path("anisette-config.json")
        state.write_private(path, client_config.export_text())
        return "Saved to Files › a-Shell › altpair-exports › anisette-config.json."

    def import_pairing(self, upload):
        """Pair › Import Pairing File."""
        path = uploads.path(upload, "pairing")
        if path is None:
            raise JobError("That file is gone. Choose it again.")
        try:
            with open(path, "rb") as f:
                remote, locked = imported.save(f.read(1 << 20))
        except (imported.ImportError_, lockdown.LockdownError) as e:
            raise JobError(str(e)) from e
        finally:
            uploads.remove(upload)
        with self.session_lock:
            if self.session is not None:
                self.session.close()
                self.session = None
        if locked is None:
            return "Imported. The VPN is needed with this pairing file."
        return "Imported. altpair connects with no VPN on Wi-Fi or Personal Hotspot, and uses the VPN as a backup."

    def export_pairing(self):
        pairing = imported.for_apps()
        if pairing is None:
            raise JobError("This iPhone isn't paired yet.")
        path = _export_path("altpair-pairing.plist")
        state.write_private(path, pairing.remote_only_xml())
        return "Saved to Files › a-Shell › altpair-exports › altpair-pairing.plist."


class _OwnTunnel:
    """A location link that closes its own tunnel too."""

    def __init__(self, link, session):
        self.link, self.session = link, session
        self.set, self.clear = link.set, link.clear

    def close(self):
        try:
            self.link.close()
        finally:
            self.session.close()


class _NoLocation:
    """--mock: nothing is sent."""

    def set(self, *_):
        pass

    clear = close = set


def _export_profile(data, name):
    name = re.sub(r"[^A-Za-z0-9.-]", "-", name) + ".mobileprovision"
    state.write_private(_export_path(name), data)
    return "Saved to Files › a-Shell › altpair-exports › %s." % name


def _export_path(name):
    d = os.path.join(os.path.expanduser("~"), "Documents", "altpair-exports")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, name)

