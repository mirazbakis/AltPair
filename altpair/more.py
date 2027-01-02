# altpair. Copyright (C) 2027 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""The rest of the page's tools, each a do_ method the controller calls by its
action's name: `app.open` is do_app_open. They answer False when busy."""

import json
import os
import re
import threading
import time

from . import accounts, anisette_settings, ashell, backups, catalog, crashes, customize, errors, history, http
from . import install_ops as ops, log as log_mod, report, settings_backup, sources, state, uploads
from .device import about, jit, jsjit, lockdown, services, session as session_mod
from .log import line as log
from .pairing import flow, imported, netinfo
from .sign import bundle

FLAGS = ("open_after", "review", "pause_vpn", "simple_icons", "sounds")
ON_BY_DEFAULT = ("review",)
# What the page may delete: everything here is downloaded or made again.
CACHES = ("ipas", "tiles", "icons", "sources", "ddi", "ddi-personalized")
CAPABILITIES = (
    # id, name, what it does, needs a paid account
    ("INCREASED_MEMORY_LIMIT", "Increased Memory Limit", "Lets the app use more RAM before iOS stops it", False),
    ("EXTENDED_VIRTUAL_ADDRESSING", "Extended Virtual Addressing", "A larger address space, used by emulators and JIT apps", False),
    ("PERSONAL_VPN", "Personal VPN", "Create and control VPN configurations", False),
    ("ACCESS_WIFI_INFORMATION", "Access Wi-Fi Information", "Read the current Wi-Fi network's name", False),
    ("HOT_SPOT", "Hotspot", "Configure Wi-Fi networks and hotspots", False),
    ("MULTIPATH", "Multipath", "Use Wi-Fi and cellular at the same time", False),
    ("NFC_TAG_READING", "NFC Tag Reading", "Read NFC tags", False),
    ("HEALTHKIT", "HealthKit", "Read and write Health data", False),
    ("HOMEKIT", "HomeKit", "Control Home accessories", False),
    ("SIRIKIT", "SiriKit", "Handle Siri requests", False),
    ("WIRELESS_ACCESSORY_CONFIGURATION", "Wireless Accessory Configuration", "Set up MFi Wi-Fi accessories", False),
    ("INTER_APP_AUDIO", "Inter-App Audio", "Share audio with other apps", False),
    ("NETWORK_EXTENSIONS", "Network Extensions", "Packet tunnels, content filters and DNS proxies", True),
    ("PUSH_NOTIFICATIONS", "Push Notifications", "Receive remote notifications", True),
    ("ASSOCIATED_DOMAINS", "Associated Domains", "Universal links and shared web credentials", True),
    ("GAME_CENTER", "Game Center", "Leaderboards, achievements and multiplayer", True),
    ("IN_APP_PURCHASE", "In-App Purchase", "Sell content inside the app", True),
    ("SIGN_IN_WITH_APPLE", "Sign in with Apple", "Let people sign in with their Apple Account", True),
    ("WALLET", "Wallet", "Add passes to Wallet", True),
    ("CLASSKIT", "ClassKit", "Share progress with Schoolwork", True),
    ("AUTOFILL_CREDENTIAL_PROVIDER", "AutoFill Credential Provider", "Offer passwords to AutoFill", True),
    ("FONT_INSTALLATION", "Fonts", "Install fonts system-wide", True),
)
PRESETS = (
    ("Emulators & JIT apps", "Increased Memory Limit and Extended Virtual Addressing",
     ("INCREASED_MEMORY_LIMIT", "EXTENDED_VIRTUAL_ADDRESSING")),
    ("VPN & network tools", "Network Extensions, Personal VPN, Wi-Fi Information and Multipath",
     ("NETWORK_EXTENSIONS", "PERSONAL_VPN", "ACCESS_WIFI_INFORMATION", "MULTIPATH")))
SUGGESTED = (("AltLoad", "https://raw.githubusercontent.com/mirazbakis/AltLoad/main/source.json"),
             ("AltStore", "https://apps.altstore.io"), ("SideStore", "https://apps.sidestore.io"),
             ("Husk", "https://raw.githubusercontent.com/Leviidev/Husk/main/altsource.json"))
STORE_SIGNER = "Apple iPhone OS Application Signing"


NOT_BACK = "Its data couldn't be put back. altpair still has it: tap Put Data Back before you use the app."


def saved_data(bundle_id):
    """Where the data of a deactivated app is kept."""
    return os.path.join(state.path("app-data"), re.sub(r"[^A-Za-z0-9.-]", "-", bundle_id) + ".zip")


def flag(key):
    return state.settings().get(key, key in ON_BY_DEFAULT) is True


def options():
    """Settings the page shows."""
    saved = state.settings()
    text = lambda k, d: saved.get(k) if isinstance(saved.get(k), str) else d
    listed = lambda k: [x for x in saved.get(k) if isinstance(x, str)] if isinstance(saved.get(k), list) else []
    return dict({k: flag(k) for k in FLAGS}, accent=text("accent", ""), certificate_name=text("certificate_name", ""),
                capabilities=listed("capabilities"), jit_pinned=listed("jit_pinned"), jit_recent=listed("jit_recent"))


def problem(text):
    from .jobs import JobError
    return JobError(text)


def _inside(path):
    """A path typed for a file in an app's container."""
    parts = [p for p in path.strip().split("/") if p]
    if len(parts) < 2 or parts[0] not in ("Documents", "Library") or any(p in (".", "..") for p in parts):
        raise problem("Type a path like Documents/pairingFile.plist.")
    return "/" + "/".join(parts)


# Apps that read pairingFile.plist in Documents, by a part of their bundle ID.
READS_PAIRING_FILE = ("stikdebug", "stikjit", "stosdebug", "antrag", "protokolle", "feather", "sparsebox", "enswilde",
                      "reynard", "ksign", "armsx")


def pairing_place(bundle_id):
    """Where an app that isn't a store looks for a pairing file, and whether it
    takes only a RemotePairing record. AltLoad's list."""
    i = bundle_id.lower()
    if i == "com.husk.app" or i.startswith("com.husk.app."):
        return "/Documents/StikJIT/pairingFile.plist", False
    if "byetunes" in i:
        return "/Documents/pairing file/pairingFile.plist", False
    if i.startswith("com.stik.") or any(p in i for p in READS_PAIRING_FILE):
        return "/Documents/pairingFile.plist", "armsx" in i
    return "/Documents/rp_pairing_file.plist", False


class MoreJobs:
    # --- this iPhone --------------------------------------------------------------------

    def do_device_info(self, _):
        return self.load("this-iphone", lambda: about.about(self.device()), {
            "product": "iPhone18,1", "version": "27.2.1", "build": "24C100",
            "battery": {"charge": 81, "health": 97, "cycles": 210, "full": 3580, "design": 3692, "temperature": 31.2,
                        "charging": False}, "storage": {"total": 256 * 10 ** 9, "free": 91 * 10 ** 9}})

    def do_device_restart(self, _):
        def work():
            self.step("Restarting", "connect")
            about.restart(self.device())
            return "This iPhone restarts now."
        return self.start("device", "Restart This iPhone", work)

    def do_devmode_show(self, _):
        def work():
            about.developer_mode(self.device(), about.SHOW)
            return "It shows now in iOS Settings › Privacy & Security › Developer Mode."
        return self.start("device", "Developer Mode", work)

    def do_devmode_on(self, _):
        def work():
            about.developer_mode(self.device(), about.TURN_ON)
            return "This iPhone restarts now. Then confirm Developer Mode."
        return self.start("device", "Developer Mode", work)

    def do_logs_start(self, request):
        self.do_logs_stop(None)
        stopped, lines = threading.Event(), []
        self._logs = (stopped, lines)
        only, problems = request["process"].strip().lower(), request["errors"]
        show = lambda on, error="": self.page_state.set_list("live-logs", {"on": on, "lines": lines[-300:]}, error)

        def add(line):
            if (not only or only in line["process"].lower()) and (not problems or line["level"] in ("error", "fault")):
                lines.append(line)
                if len(lines) > 600:
                    del lines[:300]

        def run():
            shown = -1
            reader = threading.Thread(target=read, daemon=True, name="live-logs")
            reader.start()
            while not stopped.wait(1) and reader.is_alive():
                last = (len(lines), lines[-1]["text"]) if lines else 0
                if last != shown:
                    shown = last
                    show(True)
            if self._logs and self._logs[0] is stopped:
                self.page_state.set_list("live-logs", {"on": False, "lines": lines[-300:]})
                if failed:
                    self.page_state.set_notice(failed[0], ok=False)

        failed = []

        def read():
            session = None
            try:
                if self.mock:
                    while not stopped.wait(0.7):
                        add({"time": int(time.time()), "level": "info", "process": "Delta", "text": "A line from the app"})
                    return
                main = self.device()
                session = session_mod.Session(flow.load_record(), main.where)
                self._logs_session = session
                about.watch(session, stopped.is_set, add)
            except Exception as e:
                if not stopped.is_set():
                    log("logs: %s" % e)
                    failed.append("The logs stopped. %s" % e)
            finally:
                if session is not None:
                    session.close()
        show(True)
        threading.Thread(target=run, daemon=True, name="live-logs-page").start()
        return True

    def do_logs_stop(self, _):
        if self._logs:
            self._logs[0].set()
            self.page_state.set_list("live-logs", {"on": False, "lines": self._logs[1][-300:]})
        session, self._logs_session = self._logs_session, None
        if session is not None:
            session.close()
        return True

    def do_logs_clear(self, _):
        if self._logs:
            del self._logs[1][:]
        self.page_state.set_list("live-logs", {"on": bool(self._logs) and not self._logs[0].is_set(), "lines": []})
        return True

    # --- apps on this iPhone ------------------------------------------------------------

    def do_apps_device(self, _):
        """Apps on This iPhone: every sideloaded one."""
        def work():
            session = self.device()
            ends = {}
            for p, _ in self._profiles():
                name = str((p.get("Entitlements") or {}).get("application-identifier") or "").partition(".")[2]
                ends[name] = max(ends.get(name, 0), ops.unix(p.get("ExpirationDate")) or 0)
            ours = {e.bundle_id for e in ops.installed()}
            out = []
            for a in services.installed_apps(session):
                text = lambda k: a.get(k) if isinstance(a.get(k), str) else ""
                i = text("CFBundleIdentifier")
                if i and (i in ends or i in ours or text("SignerIdentity") not in ("", STORE_SIGNER)):
                    out.append({"bundle_id": i, "name": text("CFBundleDisplayName") or text("CFBundleName") or i,
                                "version": text("CFBundleShortVersionString"), "expires": ends.get(i, 0), "ours": i in ours})
            return sorted(out, key=lambda a: a["name"].casefold())
        return self.load("device-apps", work, [
            {"bundle_id": "com.SideStore.SideStore.TEAMID", "name": "SideStore", "version": "0.7", "ours": False,
             "expires": int(time.time()) + 5 * 86400}])

    def _on_device(self, bundle_id):
        listed = (self.page_state.lists().get("device-apps") or {}).get("items") or []
        found = next((a for a in listed if a["bundle_id"] == bundle_id), None)
        if found is None:
            raise problem("That app isn't on this iPhone any more.")
        return found

    def do_app_delete(self, request):
        app = self._on_device(request["bundle_id"])

        def work():
            self.step("Removing %s" % app["name"], "connect")
            services.uninstall(self.device(), app["bundle_id"])
            ops.save_installed([e for e in ops.installed() if e.bundle_id != app["bundle_id"]])
            self.do_apps_device(None)
            return "%s was removed." % app["name"]
        return self.start("remove", "Removing %s" % app["name"], work, {"name": app["name"]})

    def do_app_open(self, request):
        e = self.entry(request["bundle_id"])

        def work():
            self._open(e)
            return "%s is open." % e.name
        return self.start("open", "Opening %s" % e.name, work, {"name": e.name})

    def _open(self, e):
        try:
            session = self.with_disk_image()
            self.step("Opening %s" % e.name)
            jit.launch(session, e.bundle_id, False)
        except jit.JitError as err:
            raise problem(str(err)) from err

    def do_app_note(self, request):
        entries = ops.installed()
        for e in entries:
            if e.bundle_id == request["bundle_id"]:
                e.note = request["text"].strip()[:200]
        ops.save_installed(entries)
        return True

    @staticmethod
    def _saved_data(bundle_id):
        return saved_data(bundle_id)

    def put_back(self, bundle_id, session):
        """The data of an app that was deactivated, once it is installed again. It is
        kept here until all of it is in the app."""
        data = self._saved_data(bundle_id)
        if not os.path.isfile(data):
            return ""
        self.step("Putting its data back", "handover")
        try:
            backups.restore(session, bundle_id, data)
        except Exception as e:
            log("activate: data not put back: %s" % e)
            return NOT_BACK
        uploads.remove_file(data)
        return "Its data is back."

    def do_app_put_back(self, request):
        e = self.entry(request["bundle_id"])

        def work():
            said = self.put_back(e.bundle_id, self.device())
            if said == NOT_BACK:
                raise problem(said)
            return said or "There's nothing to put back."
        return self.start("restore", "Putting its data back", work, {"name": e.name})

    def do_app_deactivate(self, request):
        """Frees one of a free Apple ID's three places: the data is kept here and the app removed."""
        e = self.entry(request["bundle_id"])

        def work():
            self.step("Connecting to this iPhone", "connect")
            session = self.device()
            if not os.path.isfile(e.ipa_path):
                raise problem("The IPA of %s is gone, so it couldn't be installed again." % e.name)
            info = next((a for a in services.installed_apps(session, ("GroupContainers",))
                         if a.get("CFBundleIdentifier") == e.bundle_id), None)
            if info is None:
                raise problem("%s isn't on this iPhone any more." % e.name)
            if info.get("GroupContainers") and self.ask(
                    "Deactivate %s?" % e.name, "It shares data with its extensions or other apps, and altpair can't save "
                    "that part. It would be lost.", ["Deactivate Anyway", "Cancel"]) != "Deactivate Anyway":
                raise problem("Stopped.")
            target = self._saved_data(e.bundle_id)
            if os.path.isfile(target):
                raise problem("altpair still has data of %s that isn't back in it. Tap Put Data Back first." % e.name)
            os.makedirs(os.path.dirname(target), mode=0o700, exist_ok=True)
            self.step("Saving the app's data")
            backups.save(session, e.bundle_id, e.name, target,
                         lambda n, size: self.step("Saving the app's data: %d files" % n) if n % 50 == 0 else None,
                         self._cancel.is_set)
            backups.about(target)
            self.step("Removing %s" % e.name)
            try:
                services.uninstall(session, e.bundle_id)
            except Exception:
                # Still there: the copy would only get old. Gone, or nobody can tell: it stays.
                self.close_session()
                if e.bundle_id in ops.device_ids(self.device()):
                    uploads.remove_file(target)
                    raise
            entries = ops.installed()
            for x in entries:
                if x.bundle_id == e.bundle_id:
                    x.deactivated = True
            ops.save_installed(entries)
            return "%s is deactivated: it frees a slot, and altpair keeps its data." % e.name
        return self.start("deactivate", "Deactivating %s" % e.name, work, {"name": e.name})

    def do_app_activate(self, request):
        e = self.entry(request["bundle_id"])

        def work():
            job = self.job(e.apple_id)
            e.options = e.signing_options()
            return self.sign_and_install(job, e.ipa_path, e)
        return self.start("install", "Activating %s" % e.name, work, {"name": e.name, "key": "custom"})

    def do_apps_update_all(self, _):
        newer = (self.page_state.lists().get("sources") or {}).get("items") or {}
        waiting = [e for e in ops.installed() if e.bundle_id in (newer.get("updates") or {}) and not e.deactivated]
        return self._several("Updating apps", [(e.name, e.origin, e.original_id, e.update_options(), e.apple_id)
                                               for e in waiting])

    def do_source_install_many(self, request):
        return self._several("Installing apps", [((sources.find(link, i) or {}).get("name") or i, link, i, None, "")
                                                 for link, i in request["apps"]])

    def _several(self, title, wanted):
        if not wanted:
            raise problem("There's nothing to install.")

        def work():
            self.page_state.set_job_apps([(str(n), w[0]) for n, w in enumerate(wanted)])
            failed = []
            for n, (name, link, i, opts, apple_id) in enumerate(wanted):
                if self._cancel.is_set():
                    raise problem("Stopped.")
                self.page_state.set_job_app(str(n), "working")
                try:
                    self.source_work(link, i, "", self.page_state.sign_in_apps(), opts, apple_id)()
                    self.page_state.set_job_app(str(n), "done")
                except Exception as e:
                    self.page_state.set_job_app(str(n), "failed")
                    failed.append("%s: %s" % (name, e))
            if failed:
                raise problem("; ".join(failed))
            return "Installed: %s." % ", ".join(w[0] for w in wanted)
        return self.start("refresh", title, work)

    def do_history_again(self, request):
        found = next((h for h in history.entries() if h.get("at") == request["at"] and h.get("again")), None)
        if found is None:
            raise problem("altpair doesn't know where that app came from.")
        again, sign_in = found["again"], self.page_state.sign_in_apps()
        return self.install_app(again[0], sign_in) if len(again) == 1 else self.install_from_source(*again, sign_in=sign_in)

    def do_crash_delete(self, request):
        names = [request["file"]] if request["file"] else [
            c["file"] for c in (self.page_state.lists().get("crashes") or {}).get("items") or []]

        def work():
            crashes.remove(self.device(), names)
            self.load_crashes()
            return "Deleted."
        return self.start("crash", "Deleting crash reports", work)

    # --- Pairing File to Apps -------------------------------------------------------------

    def do_pairing_place(self, request):
        app = self._on_device(request["bundle_id"])
        path = _inside(request["path"]) if request["path"].strip() else ""

        def work():
            session = self.device()
            record = imported.for_apps(session.udid)
            if record is None:
                raise problem("This iPhone isn't paired yet. Pair it first.")
            kind = self._kind(app["bundle_id"])
            if path or not ops.reads_pairing_file(kind):
                where, only_remote = pairing_place(app["bundle_id"])
                services.place(session, app["bundle_id"], path or where,
                               record.remote_only_xml() if only_remote and not path
                               else ops.with_udid(record.legacy, session))
            else:
                ops.place_pairing_file(session, app["bundle_id"], kind, record)
            return "%s now has the pairing file. Reopen the app so it picks the file up." % app["name"]
        return self.start("pairing-file", "Place Pairing File", work)

    def _kind(self, bundle_id):
        mine = next((e for e in ops.installed() if e.bundle_id == bundle_id), None)
        kind = mine.kind if mine and mine.kind else ops.kind_for(bundle_id, False)
        if kind == ops.LIVECONTAINER:
            afc = services.app_container(self.device(), bundle_id, False)
            try:
                afc.read_dir("/Documents/SideStore")
                return ops.LIVECONTAINER_SIDESTORE
            except services.ServiceError:
                return kind
            finally:
                afc.close()
        return kind

    def do_sidestore_fix(self, request):
        """Gives a SideStore that is there the sign-in settings Apple takes."""
        from . import handover
        app = self._on_device(request["bundle_id"])

        def work():
            session = self.device()
            kind = self._kind(app["bundle_id"])
            if kind not in (ops.SIDESTORE, ops.LIVECONTAINER_SIDESTORE):
                raise problem("That app isn't SideStore.")
            home = "/" if kind == ops.SIDESTORE else "/Documents/SideStore/"
            name = app["bundle_id"] if kind == ops.SIDESTORE else "com.SideStore.SideStore"
            serial = state.settings().get("sidestore_serial")
            if not isinstance(serial, str):
                from .apple.anisette import SERIAL_LETTERS
                import secrets
                serial = "".join(secrets.choice(SERIAL_LETTERS) for _ in range(10))
                state.update_settings({"sidestore_serial": serial})
            given = handover.sidestore_settings("", serial)
            wanted = {k: given[k] for k in ("customAnisetteClientInfo", "customAnisetteUserAgent",
                                            "customAnisetteSerialNumber", "useOnDeviceAnisette", "menuAnisetteURL")}
            services.merge_plist(session, app["bundle_id"], "%sLibrary/Preferences/%s.plist" % (home, name), wanted)
            services.place(session, app["bundle_id"], home + "Library/anisette-config.json", json.dumps({
                "clientInfo": wanted["customAnisetteClientInfo"], "userAgent": wanted["customAnisetteUserAgent"],
                "customSerialNumber": serial}).encode())
            return ("Close SideStore in the app switcher, open it again and sign in. If it still shows the old error, "
                    "restart your iPhone.")
        return self.start("pairing-file", "Fix SideStore Sign-In", work)

    # --- connection ------------------------------------------------------------------------

    def do_health_check(self, _):
        """Fix My Connection: in the order an install needs things."""
        def work():
            out = []
            add = lambda name, good, text="", go="": out.append({"name": name, "good": good, "text": text, "go": go})
            try:
                catalog.client().head("https://gsa.apple.com/", timeout=10).read()
                add("Internet", True)
            except http.HttpError:
                add("Internet", False, "Apple doesn't answer. Check Wi-Fi or mobile data, and turn off any other VPN.")
            direct = lockdown.direct_possible()
            looped = direct or session_mod.looped(1.5)
            add("VPN", looped, "altpair connects with no VPN here." if direct else "" if looped else
                "Turn on LocalDevVPN, or the AltLoad tunnel in WireGuard.", "" if looped else "vpn")
            paired = imported.paired()
            add("Pairing", paired, "" if paired else "This iPhone isn't paired with altpair yet.", "" if paired else "pairing")
            on = None
            if looped and paired:
                try:
                    on = services.developer_mode(self.device())
                    add("This iPhone", True)
                except session_mod.NotPaired:
                    add("This iPhone", False, "This iPhone doesn't know the pairing any more. Pair again.", "pairing")
                except Exception as e:
                    add("This iPhone", False, "altpair can't connect. Check Developer Mode, then restart the iPhone. %s" % e, "devmode")
            else:
                add("This iPhone", None, "Fix the problem above first.")
            add("Developer Mode", on, "" if on else "Fix the problem above first." if on is None else
                "Developer Mode is off. Apps you install won't open without it.", "devmode" if on is False else "")
            signed = bool(accounts.default())
            add("Apple ID", signed or None, "" if signed else "Not signed in yet.", "" if signed else "account")
            working = any(s["ms"] is not None for s in anisette_settings.status()
                          if anisette_settings.chosen() in (anisette_settings.AUTOMATIC, s["address"]))
            add("Anisette", working, "" if working else "No sign-in server answers right now. Try again in a few minutes.",
                "" if working else "anisette")
            return out
        ok = lambda n, good=True, text="", go="": {"name": n, "good": good, "text": text, "go": go}
        return self.load("health", work, [ok("Internet"), ok("VPN"), ok("Pairing", False, "This iPhone isn't paired with altpair yet.", "pairing"),
                                          ok("This iPhone", None, "Fix the problem above first.")])

    def do_connection_details(self, _):
        def work():
            found = netinfo.discover()
            kinds = (("en", "Wi-Fi or cable"), ("pdp_ip", "Mobile data"), ("utun", "VPN"), ("ipsec", "VPN"),
                     ("bridge", "Personal Hotspot"), ("ap", "Personal Hotspot"), ("lo", "This device"))
            return {"address": session_mod.LOOPBACK, "wifi": netinfo.wifi_joined(), "mobile": netinfo.cellular_up(),
                    "direct": lockdown.direct_possible(), "interfaces": [
                        {"name": n, "kind": next((k for p, k in kinds if n.startswith(p)), "Other"), "address": a}
                        for n, a in (found["inets"] + found["inet6s"])[:60]]}
        return self.load("connection", work)

    def do_connection_ask(self, _):
        def work():
            s = self.device()
            return {"product": s.properties.get("ProductType", ""), "version": s.properties.get("OSVersion", ""),
                    "services": len(s.services), "devmode": services.developer_mode(s), "direct": isinstance(s.where, lockdown.Way) and s.where.direct}
        return self.load("connection-iphone", work, {"product": "iPhone18,1", "version": "27.2.1", "services": 74,
                                                     "devmode": True, "direct": False})

    # --- settings ----------------------------------------------------------------------------

    def do_setting_flag(self, request):
        if request["key"] not in FLAGS:
            raise problem("altpair doesn't know that setting.")
        state.update_settings({request["key"]: request["on"]})
        return True

    def do_setting_color(self, request):
        if request["hex"] and not re.fullmatch(r"[0-9A-Fa-f]{6}", request["hex"]):
            raise problem("That isn't a color.")
        state.update_settings({"accent": request["hex"].upper()})
        return True

    def do_setting_certificate_name(self, request):
        state.update_settings({"certificate_name": re.sub(r"[^\w .-]", "", request["name"]).strip()[:40]})
        return True

    def do_capability_set(self, request):
        known = {c[0] for c in CAPABILITIES}
        have = [c for c in options()["capabilities"] if c in known]
        wanted = [c for c in request["ids"] if c in known]
        have = [c for c in have if c not in wanted] + (wanted if request["on"] else [])
        state.update_settings({"capabilities": have})
        return True

    def do_backup_make(self, _):
        path = self.export_path("altpair-backup.json")
        state.write_private(path, settings_backup.make())
        self.page_state.set_notice("Saved to Files › a-Shell › altpair-exports › altpair-backup.json.")
        return True

    def do_backup_restore(self, request):
        path = uploads.path(request["file"], "settings")
        if path is None:
            raise problem("That file is gone. Choose it again.")
        try:
            with open(path, "rb") as f:
                said = settings_backup.restore(f.read(settings_backup.LARGEST))
        except (settings_backup.SettingsError, ops.InstallError, ValueError) as e:
            raise problem(str(e)) from e
        finally:
            uploads.remove(request["file"])
        self.page_state.reload_settings()
        self.page_state.set_notice(said)
        return True

    def do_log_show(self, _):
        self.page_state.set_list("log", state.read_text("altpair.log")[-60000:])
        return True

    def do_log_clear(self, _):
        log_mod.clear()
        return self.do_log_show(None)

    def do_help_show(self, _):
        self.page_state.set_list("help", errors.listing())
        return True

    def do_report_show(self, request):
        self.page_state.set_list("report", report.whole(request["text"], self.page_state.vpn()))
        return True

    def do_report_open(self, request):
        link = report.link(request["text"], self.page_state.vpn())
        threading.Thread(target=ashell.open_url, args=(link, self.page_state.hidden_at), daemon=True).start()
        return True

    # --- files ---------------------------------------------------------------------------------

    def _ipas(self):
        used = {os.path.abspath(e.ipa_path): e.name for e in ops.installed() if e.ipa_path}
        out = []
        for folder in ("ipas", "uploads"):
            try:
                names = os.listdir(state.path(folder))
            except OSError:
                continue
            for name in names:
                path = os.path.join(state.path(folder), name)
                if name.endswith((".ipa", ".part")) and os.path.isfile(path):
                    out.append({"file": folder + "/" + name, "size": os.path.getsize(path),
                                "app": used.get(os.path.abspath(path), ""), "name": self._ipa_name(path)})
        return sorted(out, key=lambda i: -i["size"])

    @staticmethod
    def _ipa_name(path):
        try:
            info = bundle.peek(path)
            return ("%s %s" % (info.name, info.version)).strip()
        except Exception:
            return os.path.basename(path)

    def do_ipa_list(self, _):
        return self.load("ipas", self._ipas)

    def do_ipa_delete(self, request):
        """One downloaded IPA, or every unused one."""
        if self.busy():
            return False
        for i in self._ipas():
            if i["file"] == request["file"] or (not request["file"] and not i["app"]):
                uploads.remove_file(state.path(i["file"]))
        return self.do_ipa_list(None)

    def do_ipa_look(self, request):
        """Inside the App."""
        if request["file"] not in {i["file"] for i in self._ipas()}:
            raise problem("That file is gone. Choose it again.")
        return self.load("inside", lambda: dict(customize.inspect(state.path(request["file"]), True), file=request["file"]))

    def _folder(self, path):
        parts = [p for p in path.split("/") if p]
        if any(p in (".", "..") for p in parts):
            raise problem("That folder isn't altpair's.")
        target = os.path.join(state.home(), *parts)
        if os.path.realpath(target) != os.path.join(os.path.realpath(state.home()), *parts):
            raise problem("That folder isn't altpair's.")
        return parts, target

    @staticmethod
    def _size(path):
        if os.path.isfile(path):
            return os.path.getsize(path)
        return sum(os.path.getsize(os.path.join(b, f)) for b, _, files in os.walk(path) for f in files
                   if os.path.isfile(os.path.join(b, f)))

    def do_files_list(self, request):
        parts, target = self._folder(request["path"])

        def work():
            names = sorted(os.listdir(target), key=str.casefold)
            return {"path": "/".join(parts), "entries": [
                {"name": n, "folder": os.path.isdir(os.path.join(target, n)), "size": self._size(os.path.join(target, n)),
                 "cache": (parts + [n])[0] in CACHES} for n in names[:500]]}
        return self.load("files", work)

    def do_files_delete(self, request):
        from .other import remove_folder
        parts, target = self._folder(request["path"])
        if not parts or parts[0] not in CACHES:
            raise problem("Only caches can be deleted here.")
        if self.busy():
            return False
        remove_folder(target) if os.path.isdir(target) else uploads.remove_file(target)
        return self.do_files_list({"path": "/".join(parts[:-1])})

    # --- JIT ------------------------------------------------------------------------------------

    def do_jit_pin(self, request):
        pinned = [i for i in options()["jit_pinned"] if i != request["bundle_id"]]
        state.update_settings({"jit_pinned": (pinned + [request["bundle_id"]] if request["on"] else pinned)[-30:]})
        return True

    def do_jit_forget(self, _):
        state.update_settings({"jit_recent": []})
        return True

    def do_jit_remove_script(self, request):
        jsjit.remove(request["script"])
        return self.load_jit()

    # --- sources ----------------------------------------------------------------------------------

    def do_news_list(self, _):
        def work():
            sources.load_all(False)
            return sources.news(SUGGESTED[0][1])
        return self.load("news", work)

    # --- Customize --------------------------------------------------------------------------------

    def do_customize_share(self, request):
        kept = {k: v for k, v in customize.clean(request["changes"]).items() if k not in customize.OWN_TO_AN_APP}
        if not kept:
            raise problem("There's nothing to share yet.")
        state.write_private(self.export_path("altpair-customize.json"), json.dumps({"altpair-customize": kept}, indent=1))
        self.page_state.set_notice("Saved to Files › a-Shell › altpair-exports › altpair-customize.json.")
        return True

    def do_customize_export(self, request):
        """An unsigned IPA with the changes in it."""
        path = uploads.path(request["file"], "ipa")
        if path is None:
            raise problem("That file is gone. Choose it again.")
        opts = self.options(request.get("options"), False)

        def work():
            self.step("Reading the app", "sign")
            ipa = bundle.Ipa(path)
            if opts.remove_extensions:
                ipa.drop_extensions()
            ops.change_icon(ipa, opts)
            notes = ops.customized(ipa, opts)
            app = ipa.main_app()
            if opts.identifier:
                info = dict(app.info, CFBundleIdentifier=opts.identifier)
                ipa.write_info(app.dir, info)
            name = re.sub(r"[^\w .-]", "-", app.name)[:60] + ".ipa"
            self.step("Packing the app", "sign")
            customize.pack(ipa, self.export_path(name))
            return " ".join(["Saved to Files › a-Shell › altpair-exports › %s. It isn't signed." % name] + notes)
        return self.start("export", "Make an IPA with These Changes", work)
