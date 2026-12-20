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

import os
import threading
import time
import traceback

from . import catalog, handover, install_ops as ops, state
from .apple import portal as portal_mod
from .device import services, session as session_mod
from .log import line as log
from .pairing import flow
from .sign import bundle, p12

DEVMODE_OFF = "Developer Mode is off. Turn it on in Settings › Privacy & Security › Developer Mode, then try again."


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


STEPS = ("download", "sign", "install", "handover")


class Jobs:
    def __init__(self, page_state, signin, mock=False):
        self.page_state, self.signin, self.mock = page_state, signin, mock
        self.lock = threading.RLock()
        self.session = None
        self.session_lock = threading.Lock()
        self._thread = None
        self._answer = None
        self._answer_event = None
        self._cancel = threading.Event()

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

    def ask(self, title, message, options):
        """A question on the page; the answer, or None when cancelled."""
        event = threading.Event()
        with self.lock:
            self._answer, self._answer_event = None, event
        self._set(question={"title": str(title), "message": str(message), "options": [str(o) for o in options]})
        while not event.wait(0.5):
            if self._cancel.is_set():
                break
        with self.lock:
            answer, self._answer_event = self._answer, None
        self._set(question=None)
        return answer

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

        def run():
            started = time.monotonic()
            try:
                result = work()
                self.page_state.end_job(True, result or "Done.")
                log("job: %s done in %.1f s" % (title, time.monotonic() - started))
            except (JobError, ops.InstallError, portal_mod.PortalError, services.ServiceError,
                    session_mod.OpenError, handover.HandoverError, RuntimeError) as e:
                log("job: %s failed: %s" % (title, e))
                self.page_state.end_job(False, self._words(e))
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
        text = str(e).strip() or type(e).__name__
        return text[0].upper() + text[1:] if text else "It stopped."

    # --- the device and the Apple ID ---------------------------------------------------

    def device(self):
        why = session_mod.route()
        if why:
            raise JobError(why)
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
            record = flow.load_record()
            if record is None:
                raise JobError("This iPhone isn't paired yet. Pair it first.")

            def searching(pct):
                self.progress(session_mod.SEARCHING % pct, pct)

            where = session_mod.endpoint(searching, True)
            s = _bounded(lambda: session_mod.Session(record, where), 45, session_mod.NO_ANSWER)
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
        self.cancel()
        with self.session_lock:
            if self.session is not None:
                self.session.close()
                self.session = None

    def job(self):
        self.step("Connecting to this iPhone", "connect")
        s = self.device()
        if self.page_state.developer_mode() is False:
            raise JobError(DEVMODE_OFF)
        self.step("Checking your Apple ID", "connect")
        try:
            gs, account, team = self.signin.session()
        except Exception as e:
            log("job: no Apple session: %s" % e)
            raise JobError("Sign in with your Apple ID first.")
        settings = state.settings()
        udid = s.udid or settings.get("udid", "")
        if not udid:
            raise JobError("This iPhone's ID is unknown. Pair it again.")
        return Job(s, (gs, account), team, udid, settings.get("device_name") or "iPhone")

    def ensure_shared(self, job):
        if job.shared[0] is None:
            job.shared[0] = ops.shared(portal_mod.Portal(job.apple[0], job.apple[1]), job.team.id, job.udid,
                                       job.device_name, job.session, self.asker())

    # --- installing -------------------------------------------------------------------

    def install_app(self, key, sign_in=True):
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
                                  channel="nightly" if "nightly" in app["key"] else "")
            return self.sign_and_install(job, path, entry, sign_in)

        return self.start("install", "Installing %s" % app["name"], work,
                          {"key": app["key"], "name": app["name"]})

    def install_url(self, url, sign_in=True):
        if not isinstance(url, str) or not url.startswith("https://") or len(url) > 2048:
            raise JobError("Paste a link that starts with https://.")

        def work():
            job = self.job()
            self.step("Downloading the IPA", "download")
            release = {"version": "", "url": url, "sha256": ""}
            path = catalog.download("custom", release, self.downloading())
            info = bundle.peek(path)
            entry = ops.Installed(original_id=info.id, name=info.name, version=info.version, ipa_path=path,
                                  source_url=url)
            return self.sign_and_install(job, path, entry, sign_in)

        return self.start("install", "Installing an IPA", work, {"key": "custom", "name": "IPA"})

    def install_file(self, path, sign_in=True):
        """An IPA already on the iPhone (from the command line)."""
        def work():
            job = self.job()
            info = bundle.peek(path)
            entry = ops.Installed(original_id=info.id, name=info.name, version=info.version, ipa_path=path)
            return self.sign_and_install(job, path, entry, sign_in)

        return self.start("install", "Installing %s" % os.path.basename(path), work,
                          {"key": "custom", "name": os.path.basename(path)})

    def downloading(self):
        def show(done, total):
            pct = done * 100 // total if total else 0
            mb = lambda n: n / 1e6
            text = ("Downloading %.0f of %.0f MB" % (mb(done), mb(total))) if total else \
                ("Downloading %.0f MB" % mb(done))
            self.progress(text, pct, "download")
        return show

    def sign_and_install(self, job, ipa, entry, sign_in):
        previous = None
        old = next((e for e in ops.installed() if e.original_id == entry.original_id
                    and e.team == job.team.id), None)
        if old is not None:
            previous = (old.bundle_id, dict(old.ids))
        self.step("Signing", "sign")
        ctx = ops.Context(job.apple[0], job.apple[1], job.team, job.udid, job.device_name, job.session,
                          self.asker(), ops.Reuse(), previous)
        opts = ops.Options(main_profile=True, sign_in=sign_in)
        prepared = ops.prepare_and_sign(ctx, job.shared, ipa, opts,
                                        lambda t: self.step(t, "sign"),
                                        lambda t, p: self.progress(t, p, "sign"))
        entry.version = entry.version or prepared.version
        entry.bundle_id, entry.kind, entry.cert_serial = prepared.main_id, prepared.kind, prepared.cert_serial
        entry.ids, entry.increased_memory = prepared.ids, prepared.increased_memory
        entry.team, entry.expires, entry.options = job.team.id, prepared.expires, opts

        def status(stage, pct):
            word = "Sending" if stage == "Sending" else "Installing"
            self.progress("%s %d%%" % (word, pct), pct, "install")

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

        self.step("Sending to this iPhone", "install")
        ops.install_signed(job.session, prepared.path, entry, status)
        notes = []
        record = flow.load_record()
        if record and ops.reads_pairing_file(entry.kind):
            self.step("Giving %s the pairing file" % entry.name, "handover")
            try:
                ops.place_pairing_file(job.session, prepared.main_id, entry.kind, record)
                notes.append("It has this iPhone's pairing file.")
            except Exception as e:
                log("install: pairing file not placed: %s" % e)
        if gives:
            password = self.signin.password()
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
        first = len(ops.installed()) <= 1
        self.page_state.set_last_install({"name": entry.name, "bundle_id": entry.bundle_id, "first": first})
        return " ".join(["%s is installed." % entry.name] + notes)

    # --- My Apps ------------------------------------------------------------------------

    def refresh(self, bundle_id=""):
        def work():
            entries = ops.installed()
            if bundle_id:
                entries = [e for e in entries if e.bundle_id == bundle_id]
            if not entries:
                return "No apps to refresh."
            job = self.job()
            self.step("Checking the certificate and App IDs", "sign")
            self.ensure_shared(job)
            sh = job.shared[0]
            on_device = sh.on_device
            if on_device:
                gone = [e for e in entries if e.bundle_id not in on_device]
                if gone:
                    ops.save_installed([e for e in ops.installed() if e.bundle_id in on_device])
                    entries = [e for e in entries if e.bundle_id in on_device]
            results = ops.refresh_profiles(portal_mod.Portal(job.apple[0], job.apple[1]), job.team.id,
                                           job.session, entries, sh, lambda t: self.step(t, "sign"))
            saved = ops.installed()
            slow, done = [], []
            for e, r in zip(entries, results):
                if r[0] == "ok":
                    for s in saved:
                        if s.bundle_id == e.bundle_id:
                            s.expires = r[1] or s.expires
                            s.cert_serial = r[2]
                    done.append(e.name)
                else:
                    slow.append(e)
            ops.save_installed(saved)
            failed = []
            for e in slow:
                try:
                    if not os.path.isfile(e.ipa_path):
                        raise JobError("its IPA is gone; install it again")
                    self.sign_and_install(job, e.ipa_path, e, e.options.sign_in if e.options else False)
                    done.append(e.name)
                except Exception as err:
                    failed.append("%s: %s" % (e.name, err))
            text = "Refreshed: %s." % ", ".join(done) if done else ""
            if failed:
                raise JobError((text + " Not refreshed: " + "; ".join(failed)).strip())
            return text or "Nothing needed refreshing."

        return self.start("refresh", "Refreshing apps", work)

    def remove(self, bundle_id):
        def work():
            entries = ops.installed()
            e = next((x for x in entries if x.bundle_id == bundle_id), None)
            if e is None:
                raise JobError("altpair didn't install that app.")
            s = self.device()
            self.step("Removing %s" % e.name)
            services.uninstall(s, bundle_id)
            ops.save_installed([x for x in entries if x.bundle_id != bundle_id])
            return "%s is removed. Its App IDs stay reserved until they expire." % e.name

        return self.start("remove", "Removing an app", work)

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

    def export_pairing(self):
        record = flow.load_record()
        if record is None:
            raise JobError("This iPhone isn't paired yet.")
        path = _export_path("altpair-pairing.plist")
        state.write_private(path, record.remote_only_xml())
        return "Saved to Files › a-Shell › altpair-exports › altpair-pairing.plist."


def _export_path(name):
    d = os.path.join(os.path.expanduser("~"), "Documents", "altpair-exports")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, name)

