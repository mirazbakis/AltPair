"""Customize, tweaks, a certificate of one's own, sources, crash reports, backups and uploads."""

import base64
import hashlib
import io
import json
import os
import plistlib
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent / "engine"))

import helpers  # noqa: E402
from altpair import accounts, anisette_settings, client_config, backups, catalog, commands, more, report, settings_backup, crashes, crypto, customize, install_ops as ops, jobs, location, other, routes, sources, state, uploads, web  # noqa: E402
from altpair.apple import anisette, gsa, portal  # noqa: E402
from altpair import mobile_data  # noqa: E402
from altpair.device import about, dvt, jit, lockdown, mounter, session as session_mod  # noqa: E402
from altpair.pairing import flow, identity, imported, netinfo  # noqa: E402
from altpair.device import services  # noqa: E402
from altpair.sign import bundle, codesign, p12  # noqa: E402


class Home(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="altpair-features-")
        self.addCleanup(shutil.rmtree, self.home, True)
        patch = mock.patch.object(state, "home", return_value=self.home)
        patch.start()
        self.addCleanup(patch.stop)


def library(*loads):
    """A small arm64 library with room for load commands, which loads `loads`."""
    commands = b""
    for name in loads:
        raw = name.encode() + b"\0"
        size = (24 + len(raw) + 7) // 8 * 8
        commands += (struct.pack("<6I", 0xC, size, 24, 2, 0, 0) + raw).ljust(size, b"\0")
    data = bytearray(helpers.macho(0x8000))
    count, size = struct.unpack_from("<II", data, 16)
    data[32 + size:32 + size + len(commands)] = commands
    struct.pack_into("<II", data, 16, count + len(loads), size + len(commands))
    return bytes(data)


def loads_of(data):
    out, at = [], 32
    for _ in range(struct.unpack_from("<I", data, 16)[0]):
        kind, size = struct.unpack_from("<II", data, at)
        if kind in customize.LOADS:
            out.append(data[at + 24:at + size].split(b"\0")[0].decode())
        at += size
    return out


def an_ipa(path, extra=()):
    info = plistlib.dumps({"CFBundleIdentifier": "com.a", "CFBundleExecutable": "A", "CFBundleName": "A",
                           "CFBundleShortVersionString": "1.0", "CFBundlePackageType": "APPL"})
    helpers.make_ipa(path, [
        ("Payload/A.app/Info.plist", info, 0o644), ("Payload/A.app/A", helpers.macho(0x8000), 0o755),
        ("Payload/A.app/tr.lproj/InfoPlist.strings", '/* x */\n"CFBundleDisplayName" = "Eski";\n'.encode("utf-16"), 0o644),
        *extra])


class Customizing(Home):
    def tweak(self, name, data):
        return uploads.save("tweak", name, len(data), io.BytesIO(data).read)

    def deb(self, files):
        body = io.BytesIO()
        with tarfile.open(fileobj=body, mode="w:xz") as t:
            for name, data in files:
                i = tarfile.TarInfo(name)
                i.size = len(data)
                t.addfile(i, io.BytesIO(data))
        part = lambda n, d: n.ljust(16).encode() + b"0".ljust(12) + b"0".ljust(6) * 2 + b"100644".ljust(8) + \
            str(len(d)).ljust(10).encode() + b"`\n" + d + b"\n" * (len(d) % 2)
        return b"!<arch>\n" + part("debian-binary", b"2.0\n") + part("data.tar.xz", body.getvalue())

    def test_a_name_in_every_language_and_a_tweak_that_hooks(self):
        ipa_path = os.path.join(self.home, "a.ipa")
        an_ipa(ipa_path)
        hook = library("/Library/Frameworks/CydiaSubstrate.framework/CydiaSubstrate", "/usr/lib/libSystem.B.dylib",
                       "/usr/lib/libsubstrate.dylib", "/Library/Other.dylib")
        deb = self.deb([("./Library/MobileSubstrate/DynamicLibraries/T.dylib", hook),
                        ("./Library/MobileSubstrate/DynamicLibraries/T.plist", b"x"),
                        ("./Library/Application Support/T.bundle/a.txt", b"hello")])
        opts = ops.Options(name="Yeni Ad", tweaks=[[self.tweak("T.deb", deb), "T.deb"]])
        self.assertEqual(ops.Options.of(json.loads(json.dumps(opts.json()))).json(), opts.json())
        ipa = bundle.Ipa(ipa_path)
        notes = ops.customized(ipa, opts)
        self.assertEqual(len(notes), 1)
        self.assertIn("Other.dylib", notes[0])
        identity, _, _ = helpers.identity()
        plan = bundle.Plan(identity, {"Payload/A.app": bundle.Signing("com.a.T", b"p", {"application-identifier": "T.com.a.T"})})
        out = os.path.join(self.home, "out.ipa")
        ipa.write(bundle.sign(ipa, plan, out))
        with zipfile.ZipFile(out) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(plistlib.loads(z.read("Payload/A.app/Info.plist"))["CFBundleDisplayName"], "Yeni Ad")
            self.assertEqual(plistlib.loads(z.read("Payload/A.app/tr.lproj/InfoPlist.strings"))["CFBundleDisplayName"], "Yeni Ad")
            self.assertEqual(z.read("Payload/A.app/T.bundle/a.txt"), b"hello")
            self.assertEqual(loads_of(z.read("Payload/A.app/A"))[-1], "@executable_path/Frameworks/T.dylib")
            self.assertEqual(loads_of(z.read("Payload/A.app/Frameworks/T.dylib")), [
                "@loader_path/CydiaSubstrate.framework/CydiaSubstrate", "/usr/lib/libSystem.B.dylib",
                "@loader_path/libsubstrate.dylib", "/Library/Other.dylib"])
            self.assertIn("Payload/A.app/Frameworks/CydiaSubstrate.framework/CydiaSubstrate", z.namelist())
            self.assertIn("Payload/A.app/Frameworks/libsubstrate.dylib", z.namelist())

    def test_files_that_are_no_tweaks_are_refused(self):
        ipa_path = os.path.join(self.home, "a.ipa")
        an_ipa(ipa_path)
        for name, data in (("a.dylib", b"text"), ("a.deb", b"text"), ("a.zip", b"PK"), ("b.deb", self.deb([("./x", b"y")]))):
            with self.assertRaises(ops.InstallError, msg=name):
                ops.customized(bundle.Ipa(ipa_path), ops.Options(tweaks=[[self.tweak(name, data), name]]))
        with self.assertRaises(ops.InstallError):
            ops.customized(bundle.Ipa(ipa_path), ops.Options(tweaks=[["tweak-0000000000000000.dylib", "gone.dylib"]]))

    def test_a_certificate_of_ones_own(self):
        d = helpers.scratch("own")
        key, cert, file = (os.path.join(d, n) for n in ("k.pem", "c.pem", "c.p12"))
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=Somebody", "-days", "2",
                        "-keyout", key, "-out", cert], check=True, capture_output=True)
        subprocess.run(["openssl", "pkcs12", "-export", "-inkey", key, "-in", cert, "-out", file, "-passout", "pass:pw"],
                       check=True, capture_output=True)
        leaf = subprocess.run(["openssl", "x509", "-in", cert, "-outform", "DER"], check=True, capture_output=True).stdout
        import datetime

        def profile(identifier="TEAMID1234.*", certificates=(leaf,), **more):
            return b"cms" + plistlib.dumps(dict({
                "Entitlements": {"application-identifier": identifier}, "DeveloperCertificates": list(certificates),
                "ExpirationDate": datetime.datetime.now() + datetime.timedelta(days=1)}, **more)) + b"end"
        data = Path(file).read_bytes()
        own = ops.OwnCertificate(data, "pw", profile())
        self.assertEqual((own.name, own.team, own.app_identifier("com.a")), ("Somebody", "TEAMID1234", "com.a"))
        self.assertEqual(ops.OwnCertificate(data, "pw", profile("TEAMID1234.com.x.*")).app_identifier("com.a"), "com.x.a")
        self.assertEqual(ops.OwnCertificate(data, "pw", profile("TEAMID1234.com.y")).app_identifier("com.a"), "com.y")
        for password, bad in (("no", profile()), ("pw", profile(certificates=())), ("pw", profile(ProvisionedDevices=["A"]))):
            with self.assertRaises(ops.InstallError):
                ops.OwnCertificate(data, password, bad, "B")
        ipa_path = os.path.join(self.home, "a.ipa")
        an_ipa(ipa_path, [
            ("Payload/A.app/PlugIns/W.appex/Info.plist", plistlib.dumps({"CFBundleIdentifier": "com.a.w", "CFBundleExecutable": "W"}), 0o644),
            ("Payload/A.app/PlugIns/W.appex/W", helpers.macho(0x8000), 0o755)])
        with mock.patch.object(ops, "chain_for", return_value=[]):
            ready = ops.sign_with_certificate(ops.OwnCertificate(data, "pw", profile("TEAMID1234.com.y")), ipa_path,
                                              ops.Options(sign_in=False), lambda t: None, lambda t, p: None)
        self.assertEqual(ready.main_id, "com.y")
        with zipfile.ZipFile(ready.path) as z:
            self.assertEqual(plistlib.loads(z.read("Payload/A.app/PlugIns/W.appex/Info.plist"))["CFBundleIdentifier"], "com.y.w")
            signed = z.read("Payload/A.app/PlugIns/W.appex/W")
            self.assertIn(b"TEAMID1234.com.y</string>", signed)


class CustomizeMore(Home):
    """Customize: Info.plist, files, libraries, URL schemes, entitlements, extensions."""

    def setUp(self):
        super().setUp()
        self.path = os.path.join(self.home, "a.ipa")
        info = plistlib.dumps({
            "CFBundleIdentifier": "com.a", "CFBundleExecutable": "A", "CFBundleName": "A", "CFBundleVersion": "7",
            "CFBundleShortVersionString": "1.0", "UISupportedDevices": ["x"], "UIBackgroundModes": ["audio"],
            "CFBundleURLTypes": [{"CFBundleURLSchemes": ["old"]}]})
        part = [("Payload/A.app/%s" % n, d, 0o644) for n, d in (
            ("Info.plist", info), ("Frameworks/X.framework/a", b"1"), ("PlugIns/W.appex/b", b"2"), ("Watch/w", b"3"),
            ("keep.txt", b"4"))]
        helpers.make_ipa(self.path, part + [("Payload/A.app/A", library(
            "@rpath/Added.dylib", "/usr/lib/libSystem.B.dylib"), 0o755)])

    def changed(self, **changes):
        opts = ops.Options(changes=changes)
        self.assertEqual(opts.changes, changes)
        self.assertEqual(ops.Options.of(json.loads(json.dumps(opts.json()))).changes, changes)
        ipa = bundle.Ipa(self.path)
        ops.customized(ipa, opts)
        return ipa, ipa.main_app()

    def test_info_and_schemes(self):
        _, app = self.changed(version="2.0", build="9", minimum_os="15.0", appearance="Dark", file_sharing=True,
                              http=True, remove_device_limits=True, remove_background=True, add_url_schemes=["my-app"])
        i = app.info
        self.assertEqual((i["CFBundleShortVersionString"], i["CFBundleVersion"], i["MinimumOSVersion"],
                          i["UIUserInterfaceStyle"]), ("2.0", "9", "15.0", "Dark"))
        self.assertTrue(i["UIFileSharingEnabled"] and i["NSAppTransportSecurity"]["NSAllowsArbitraryLoads"])
        self.assertNotIn("UISupportedDevices", i)
        self.assertNotIn("UIBackgroundModes", i)
        self.assertEqual([t["CFBundleURLSchemes"] for t in i["CFBundleURLTypes"]], [["old"], ["my-app"]])
        _, app = self.changed(remove_url_schemes=True, add_url_schemes=["b"])
        self.assertEqual([t["CFBundleURLSchemes"] for t in app.info["CFBundleURLTypes"]], [["b"]])
        with self.assertRaises(ops.InstallError):
            self.changed(add_url_schemes=["1 x"])

    def test_files_and_libraries_are_taken_out(self):
        ipa, _ = self.changed(remove_files=["PlugIns/W.appex", "Frameworks/X.framework"], remove_watch=True,
                              drop_libraries=["@rpath/Added.dylib"])
        self.assertEqual(sorted(ipa.files), ["Payload/A.app/A", "Payload/A.app/Info.plist", "Payload/A.app/keep.txt"])
        self.assertEqual(sorted(ipa.order), sorted(ipa.files))
        self.assertEqual(loads_of(ipa.files["Payload/A.app/A"].data),
                         ["@loader_path/-", "/usr/lib/libSystem.B.dylib"])
        for bad in ("Info.plist", "A", "../x", "a//b", "/etc"):
            with self.assertRaises(ops.InstallError, msg=bad):
                self.changed(remove_files=[bad])

    def test_liquid_glass_changes_the_sdk(self):
        data = bytearray(library())
        count, size = struct.unpack_from("<II", data, 16)
        struct.pack_into("<6I", data, 32 + size, 0x32, 24, 2, 0x0F0000, 0x120000, 0)
        struct.pack_into("<II", data, 16, count + 1, size + 24)
        sdk = lambda: struct.unpack_from("<I", data, 32 + size + 16)[0]
        customize._change_sdk(data, True)
        self.assertEqual(sdk(), customize.SDK_26)
        customize._change_sdk(data, False)
        self.assertEqual(sdk(), customize.SDK_18)

    def test_what_is_inside(self):
        found = customize.inspect(self.path)
        self.assertEqual((found["name"], found["bundle_id"], found["version"], found["build"]), ("A", "com.a", "1.0", "7"))
        self.assertEqual(found["files"], ["Frameworks/X.framework", "keep.txt", "PlugIns/W.appex", "Watch/w"])
        self.assertEqual(found["libraries"], ["@rpath/Added.dylib"])
        self.assertFalse(found["encrypted"])

    def test_an_extension_from_a_zip(self):
        body = io.BytesIO()
        with zipfile.ZipFile(body, "w") as z:
            z.writestr("x/E.appex/Info.plist", plistlib.dumps({"CFBundleIdentifier": "org.other.ext", "CFBundleExecutable": "E"}))
            z.writestr("x/E.appex/E", helpers.macho(0x8000))
            z.writestr("Other.app/PlugIns/No.appex/Info.plist", b"x")
        name = uploads.save("tweak", "e.zip", len(body.getvalue()), io.BytesIO(body.getvalue()).read)
        ipa = bundle.Ipa(self.path)
        ops.customized(ipa, ops.Options(tweaks=[[name, "e.zip"]]))
        self.assertEqual([b.id for b in ipa.bundles() if b.kind == bundle.EXTENSION], ["com.a.ext"])
        self.assertFalse([p for p in ipa.files if "No.appex" in p])

    def test_entitlements_and_what_the_page_may_send(self):
        found = customize.read_entitlements(plistlib.dumps({"application-identifier": "X.y", "get-x": True, "a": ["b"]}))
        self.assertEqual(found, {"get-x": True, "a": ["b"]})
        for bad in (b"no", plistlib.dumps({}), plistlib.dumps([1]), plistlib.dumps({"application-identifier": "X"})):
            with self.assertRaises(customize.CustomizeError):
                customize.read_entitlements(bad)
        have = {"application-identifier": "T.com.a", "get-task-allow": True}
        customize.entitle(have, {"entitlements": dict(found, **{"application-identifier": "evil"})})
        self.assertEqual(have, {"application-identifier": "T.com.a", "get-task-allow": True, "get-x": True, "a": ["b"]})
        ok = lambda c: web._valid_options({"changes": c})
        self.assertTrue(ok({"version": "1.0", "game_mode": True, "entitlements": found}))
        for bad in ({"version": "<x>"}, {"nope": True}, {"game_mode": "yes"}, {"minimum_os": "1"}, {"remove_files": "a"},
                    {"entitlements": {"a": None}}, []):
            self.assertFalse(ok(bad), bad)

    def test_an_update_keeps_the_choices_but_not_the_version(self):
        e = ops.Installed(options=ops.Options(name="N", identifier="com.x.y", changes={"version": "2", "http": True}))
        self.assertEqual(e.signing_options().changes, {"version": "2", "http": True})
        self.assertEqual((e.update_options()["changes"], e.update_options()["identifier"]), ({"http": True}, "com.x.y"))


class JitScreen(Home):
    def test_the_script_picked_for_an_app(self):
        self.assertEqual(jit.chosen("com.a"), "")
        jit.pick("com.a", "legacy")
        self.assertEqual(jit.chosen("com.a"), "legacy")
        jit.pick("com.a", "nonsense")
        self.assertEqual(jit.chosen("com.a"), "")

    def test_stop_lets_the_app_go(self):
        sent = []
        interrupted = threading.Event()

        class Gdb:
            stopping = threading.Event()

            def send_raw(self, data):
                sent.append(data)
                interrupted.set()

            def command(self, packet, timeout=20):
                sent.append(packet)
                if packet == "c":
                    interrupted.wait(10)
                    return "T11thread:1;20:0010000000000000;"
                return "00000000"
        gdb, how = Gdb(), []
        entry = {"bundle_id": "com.a", "name": "A", "script": "Universal", "gdb": gdb}
        with mock.patch.object(jit, "_active", [entry]):
            self.assertEqual(jit.active(), [{"bundle_id": "com.a", "name": "A", "script": "Universal"}])
            t = threading.Thread(target=lambda: how.append(jit._served(gdb, jit.UNIVERSAL_JS)))
            t.start()
            self.assertFalse(jit.stop("com.b"))
            self.assertTrue(jit.stop("com.a"))
            t.join(10)
        self.assertEqual(how, ["detached"])
        self.assertEqual(sent[-1], "D")
        self.assertIn(b"\x03", sent)

    def test_apps_inside_livecontainer(self):
        class Files:
            def read_dir(self, path):
                return ["b.app", "a.app", "broken.app", "x.txt"]

            def read_file(self, path, limit):
                if "broken" in path:
                    raise services.ServiceError("gone")
                return plistlib.dumps({"CFBundleName": path.split("/")[-2][0], "CFBundleIdentifier": "com.x"})

            def close(self):
                pass
        with mock.patch.object(services, "app_container", return_value=Files()):
            self.assertEqual([(a["folder"], a["name"]) for a in jit.contained_apps(None, "h")], [("a.app", "a"), ("b.app", "b")])


class PortalChanges(Home):
    """Developer Portal: what Apple is asked, and the profiles on the iPhone."""

    def portal(self):
        sent = []

        class Fake(portal.Portal):
            def call(self, endpoint, team=None, body=None):
                sent.append((endpoint, body))
                return {"listApplicationGroups": {"applicationGroupList": [
                            {"applicationGroup": "G1", "name": "One", "identifier": "group.a"}]},
                        "listDevices": {"devices": [{"deviceId": "D1", "deviceNumber": "U", "name": "Old"}]},
                        "updateAppId": {}}.get(endpoint, {})
        return Fake(None, None), sent

    def test_requests(self):
        p, sent = self.portal()
        p.rename_group("T", p.groups("T")[0], "New!")
        p.delete_group("T", "G1")
        p.rename_device("T", p.devices("T")[0], "Mine")
        p.remove_device("T", p.devices("T")[0])
        p.set_groups("T", portal.AppId("A", "com.a", "A", {}, 0), ["G1", "G2"])
        asked = [s for s in sent if not s[0].startswith("list")]
        self.assertEqual(asked, [
            ("updateApplicationGroup", {"applicationGroup": "G1", "identifier": "group.a", "name": "New"}),
            ("deleteApplicationGroup", {"applicationGroup": "G1"}),
            ("updateDevice", {"deviceId": "D1", "deviceNumber": "U", "name": "Mine"}),
            ("deleteDevice", {"deviceId": "D1", "deviceNumber": "U"}),
            ("updateAppId", {"APG3427HIY": True, "appIdId": "A"}),
            ("assignApplicationGroupToAppId", {"appIdId": "A", "applicationGroups": ["G1", "G2"]})])

    def test_bad_names_never_reach_apple(self):
        j = jobs.Jobs(web.PageState(mock=True), None, mock=True)
        for call in (lambda: j.add_app_id("nodots", "x"), lambda: j.change_group("add", identifier="com.a"),
                     lambda: j.change_device("add", udid="123")):
            with self.assertRaises(jobs.JobError):
                call()

    def test_profiles_on_this_iphone(self):
        asked = []

        class Conn:
            def request(self, value):
                asked.append(value)
                return {"Status": 0, "Payload": [b"p1", b"p2"]}

            def close(self):
                pass
        with mock.patch.object(services.ServiceConn, "open", return_value=Conn()):
            self.assertEqual(services.profiles(None), [b"p1", b"p2"])
            services.remove_profile(None, "U")
        self.assertEqual(asked[1], {"MessageType": "Remove", "ProfileID": "U", "ProfileType": "Provisioning"})


class SourceVersions(Home):
    def test_the_newest_that_runs_here(self):
        data = json.dumps({"name": "S", "apps": [{
            "bundleIdentifier": "com.a", "name": "A", "screenshots": ["https://x/1.png", {"imageURL": "https://x/2.png"}, "http://no"],
            "versions": [{"version": v, "downloadURL": "https://x/a.ipa", "minOSVersion": low, "maxOSVersion": high}
                         for v, low, high in (("3", "28.0", ""), ("2", "26.0", "27"), ("1", "15.0", "26.9"))]}]}).encode()
        link = "https://s/a.json"
        with mock.patch.dict(sources._read, {link: sources.parse(data)}, clear=True), \
                mock.patch.object(sources.ashell, "ios_version", return_value="27.2.1"):
            app = sources.find(link, "com.a")
            self.assertEqual([sources.runs(v) for v in app["versions"]], [False, True, False])
            shown = sources.details(link, "com.a")
            self.assertEqual((shown["version"], shown["shots"], len(shown["versions"])), ("2", 2, 3))
            entry = ops.Installed(bundle_id="com.a.T", original_id="com.a", origin=link, version="1")
            self.assertEqual(sources.updates([entry]), {"com.a.T": "2"})
            entry.version = "2"
            self.assertEqual(sources.updates([entry]), {})
            self.assertIsNone(sources.screenshot(link, "com.a", 5))


class Location(Home):
    def test_route_files(self):
        gpx = b'<gpx xmlns="x"><wpt lat="1" lon="2"/><trk><trkseg><trkpt lat="45" lon="9"/><trkpt lat="45.01" lon="9"/></trkseg></trk></gpx>'
        kml = b'<kml><LineString><coordinates>9,45,0 9.5,45.5,0</coordinates></LineString></kml>'
        geo = json.dumps({"features": [{"geometry": {"type": "LineString", "coordinates": [[9, 45], [9.5, 45.5]]}}]}).encode()
        named = json.dumps([{"lat": 45, "lng": 9}, {"lat": "45.5", "lng": "9.5"}]).encode()
        self.assertEqual(routes.read(gpx), [(45.0, 9.0), (45.01, 9.0)])
        for data in (kml, geo, named, b"lat,lon\n45,9\n45.5;9.5\n"):
            self.assertEqual(routes.read(data), [(45.0, 9.0), (45.5, 9.5)])
        for bad in (b"", b"hello", b"[1]", b'<!DOCTYPE x [<!ENTITY a "b">]><gpx/>', b"999,1\n2,999"):
            with self.assertRaises(routes.RouteError, msg=bad):
                routes.read(bad)

    def test_going_along_a_route(self):
        r = routes.Route([(0, 0), (0, 1), (1, 1)])
        self.assertAlmostEqual(r.length / 1000, 222.39, 1)
        self.assertEqual(r.position(-5), (0, 0))
        self.assertEqual(r.position(1e9), (1, 1))
        lat, lon = r.position(r.length / 4)
        self.assertAlmostEqual(lon, 0.5, 3)

    def spoofer(self):
        sent = []
        s = location.Spoofer()
        link = SimpleNamespace(set=lambda a, b: sent.append((a, b)), clear=lambda: sent.append("clear"),
                               close=lambda: sent.append("close"))
        return s, link, sent

    def test_moving_and_stopping(self):
        s, link, sent = self.spoofer()
        s.start(link, (1.0, 2.0))
        self.assertTrue(s.snapshot()["on"])
        s.move((3.0, 4.0))
        end = time.monotonic() + 5
        while (3.0, 4.0) not in sent and time.monotonic() < end:
            time.sleep(0.01)
        s.stop(5)
        self.assertEqual(sent[0], (1.0, 2.0))
        self.assertEqual(sent[-2:], ["clear", "close"])
        self.assertFalse(s.snapshot()["on"])

    def test_the_end_of_a_route(self):
        for end, still, place in (("stay", True, (0, 0.001)), ("stop", False, (0, 0.001)), ("again", True, None), ("back", True, None)):
            s, _, _ = self.spoofer()
            s.use([(0, 0), (0, 0.001)])
            s.drive(50, end)
            self.assertEqual(s._step(1000), still, end)
            self.assertEqual(s.driving, end != "stay", end)
            if place:
                self.assertEqual(s.place, place)
            self.assertEqual(s.forward, end != "back")

    def test_places(self):
        location.save_place(" Home ", 45.5, 9.1)
        self.assertEqual(location.find("home"), ("Home", (45.5, 9.1)))
        self.assertEqual(location.find("1.5, -2")[1], (1.5, -2.0))
        location.rename_place(location.places()[0]["id"], "Work")
        self.assertEqual(location.places()[0]["name"], "Work")
        location.remove_place(location.places()[0]["id"])
        self.assertEqual(location.places(), [])
        with self.assertRaises(location.LocationError):
            location.save_place("x", 100, 0)

    def test_what_the_iphone_is_told(self):
        answers, sent = [], []

        def answer(identifier, turn, kind=0):
            body = struct.pack("<BBBBIII", kind, 0, 0, 0, 0, 0, 0)
            return struct.pack("<IIHHIIIiI", dvt.MAGIC, 32, 0, 1, len(body), identifier, turn, 0, 0) + body

        class Conn:
            data = answer(1, 0, 2)

            def write_all(self, packet):
                sent.append(packet)
                self.data += answer(99, 0, 2) + answer(struct.unpack_from("<I", packet, 16)[0], 1, answers.pop(0))

            def read_exact(self, n, timeout=0):
                out, self.data = self.data[:n], self.data[n:]
                return out

            def close(self):
                pass
        answers += [0, 0, 4]
        link = dvt.Location(SimpleNamespace(connect=lambda names: Conn()))
        link.set(45.5, 9.25)
        aux = struct.unpack_from("<I", sent[1], 36)[0]
        self.assertEqual(dvt.unarchived(sent[1][48 + aux:]), "simulateLocationWithLatitude:longitude:")
        self.assertEqual(struct.unpack_from("<i", sent[1], 24)[0], 1)
        size = struct.unpack_from("<I", sent[1], 48 + 16 + 8)[0]
        self.assertEqual(dvt.unarchived(sent[1][48 + 16 + 12:][:size]), "45.5")
        with self.assertRaises(dvt.DvtError):
            link.clear()


class AnotherIPhone(Home):
    def test_addresses(self):
        self.assertEqual(other.address(" 192.168.1.20 "), "192.168.1.20")
        self.assertEqual(other.address(""), "")
        for bad in ("8.8.8.8", "127.0.0.1", "x", "192.168.1"):
            with self.assertRaises(other.OtherError, msg=bad):
                other.address(bad)

    def test_a_guest_leaves_nothing(self):
        before = accounts.folder("a@example.com")
        with open(state.path("anisette-x.plist"), "w") as f:
            f.write("mine")
        with self.assertRaises(ValueError), other.guest("A@example.com"):
            inside = accounts.folder("a@example.com")
            self.assertNotEqual(inside, before)
            accounts.adopt_anisette("a@example.com")
            self.assertEqual(os.listdir(inside), [])
            os.makedirs(os.path.join(inside, "deep"))
            Path(inside, "deep", "signing-key.der").write_bytes(b"k")
            raise ValueError
        self.assertEqual(accounts.folder("a@example.com"), before)
        self.assertFalse(os.path.exists(inside))
        self.assertEqual(accounts.emails(), [])
        self.assertEqual(sorted(os.listdir(self.home)), ["anisette-x.plist"])
        os.makedirs(os.path.join(self.home, "guest-old"))
        other.clean()
        self.assertFalse(os.path.exists(os.path.join(self.home, "guest-old")))

    def paired(self):
        record = identity.PairingRecord(identity.HostIdentity.generate(), identity.Peer(udid="U", name="Their iPhone"))
        record.address = "192.168.1.20"
        with mock.patch.object(flow, "run", return_value=record) as run:
            found = other.pair("", lambda *a: None, None)
        self.addCleanup(other.forget)
        self.assertEqual(run.call_args.args[2], "")
        return found

    def test_pairing_is_only_in_memory(self):
        found = self.paired()
        self.assertEqual(other.devices(), [{"id": found.id, "name": "Their iPhone", "address": "192.168.1.20"}])
        self.assertFalse(os.path.exists(flow.record_path()))
        other.forget(found.id)
        self.assertEqual(other.devices(), [])

    def test_connecting_looks_for_the_port(self):
        found = self.paired()
        with mock.patch.object(session_mod, "knock", side_effect=lambda h, p, t: "answered" if p == 50000 else "closed"), \
                mock.patch.object(session_mod, "advertised_ports", return_value=[50000]), \
                mock.patch.object(session_mod, "Session") as session:
            other.connect(found)
            session.assert_called_with(found.record, ("192.168.1.20", 50000))
            with self.assertRaises(other.OtherError):
                other.connect(found, port=1234)

    def test_a_whole_install_keeps_nothing_of_theirs(self):
        found = self.paired()
        name = uploads.save("ipa", "a.ipa", 1, io.BytesIO(b"x").read)
        page = web.PageState()
        j = jobs.Jobs(page, SimpleNamespace(session=None), mock=False)
        session = SimpleNamespace(udid="U", close=lambda: None)
        team = SimpleNamespace(id="T", name="Team")
        ready = ops.Prepared(os.path.join(self.home, "signed.ipa"), 1, "com.a.T", 0, "1", {}, False, "", "", [])
        with mock.patch.object(other, "connect", return_value=session), \
                mock.patch.object(services, "developer_mode", return_value=True), \
                mock.patch.object(j, "_guest_session", return_value=("gs", "account", team)), \
                mock.patch.object(ops, "prepare_and_sign", return_value=ready) as sign, \
                mock.patch.object(services, "install") as install:
            j.install_other({"id": found.id, "address": "", "port": "", "email": "o@example.com", "password": "secret-pw",
                             "key": "", "file": name, "name": "a.ipa", "options": {}})
            j._thread.join(10)
        result = page.snapshot()["job"]
        self.assertTrue(result["ok"], result["result"])
        self.assertEqual(sign.call_args.args[0].udid, "U")
        self.assertIs(install.call_args.args[0], session)
        self.assertEqual((ops.installed(), other.devices(), accounts.emails()), ([], [], []))
        kept = b"".join(p.read_bytes() for p in Path(self.home).rglob("*") if p.is_file())
        self.assertNotIn(b"secret-pw", kept)
        self.assertNotIn(b"o@example.com", kept)


class Tools(Home):
    """The rest of AltLoad's tools."""

    def test_sidestore_gets_its_files_as_altload_gives_them(self):
        remote = identity.PairingRecord(identity.HostIdentity.generate(), identity.Peer()).remote_only_xml()
        locked = plistlib.dumps({"HostID": "H", "UDID": "U"})
        session = SimpleNamespace(udid="U")
        for record, protocol, names in (
                (imported.ForApps(remote, remote), "rppairing", ["ALTPairingFile.mobiledevicepairing", "PairingFile_RemoteRP.plist"]),
                (imported.ForApps(remote, locked), "lockdown", ["ALTPairingFile.mobiledevicepairing", "PairingFile_Lockdown.plist", "PairingFile_RemoteRP.plist"])):
            there = FakeContainer({})
            with mock.patch.object(services, "app_container", return_value=there):
                ops.place_pairing_file(session, "com.SideStore.SideStore.T", ops.SIDESTORE, record)
            self.assertEqual(sorted(p.rsplit("/", 1)[1] for p in there.files if p.startswith("/Documents/")), names)
            self.assertTrue(all(plistlib.loads(there.files["/Documents/" + n])["UDID"] == "U" for n in names))
            prefs = plistlib.loads(there.files["/Library/Preferences/com.SideStore.SideStore.T.plist"])
            self.assertEqual((prefs["activePairingProtocol"], prefs["isPairingReset"]), (protocol, False))
        there = FakeContainer({})
        with mock.patch.object(services, "app_container", return_value=there):
            ops.place_pairing_file(session, "com.rileytestut.AltStore.T", ops.ALTSTORE, imported.ForApps(remote, remote))
        self.assertNotIn("UDID", plistlib.loads(there.files["/Documents/ALTPairingFile.plist"]))

    def test_where_apps_look_for_a_pairing_file(self):
        for i, path, only in (("com.husk.app.T", "/Documents/StikJIT/pairingFile.plist", False),
                              ("com.stik.js.T", "/Documents/pairingFile.plist", False),
                              ("com.armsx2.T", "/Documents/pairingFile.plist", True),
                              ("com.a.T", "/Documents/rp_pairing_file.plist", False)):
            self.assertEqual(more.pairing_place(i), (path, only))

    def test_livecontainer_is_followed_when_it_opens_again(self):
        apps = [{"CFBundleIdentifier": "com.kdt.livecontainer.T", "Path": "/private/var/x/LC.app"}]
        tokens = [{"processIdentifier": p, "executableURL": {"relative": "file:///private/var/x/LC.app" + n}}
                  for p, n in ((7, "/LC"), (8, "/PlugIns/W.appex/W"), (9, "/LC"))]
        with mock.patch.object(services, "installed_apps", return_value=apps), \
                mock.patch.object(jit, "_invoke", return_value=({"processTokens": tokens}, {})):
            self.assertEqual(jit.reopened(None, "com.kdt.livecontainer.T", 7), 9)
            self.assertIsNone(jit.reopened(None, "com.gone", 7))
        first = SimpleNamespace(stopping=threading.Event())
        entry = {"gdb": first}
        with mock.patch.object(jit, "reopened", side_effect=[9, None]) as again, \
                mock.patch.object(jit, "attach", return_value=(SimpleNamespace(close=lambda: None), SimpleNamespace())), \
                mock.patch.object(jit, "_served", return_value="ended"):
            jit._follow(None, "com.kdt.livecontainer.T", "LC", 7, entry, jit.UNIVERSAL_JS, "ended")
            self.assertEqual([c.args[2] for c in again.call_args_list], [7, 9])
            self.assertIs(entry["gdb"].stopping, first.stopping)
            self.assertEqual(jit._follow(None, "com.other", "O", 7, entry, jit.UNIVERSAL_JS, "ended"), "ended")

    def setUp(self):
        super().setUp()
        self.page = web.PageState(mock=True)
        self.jobs = jobs.Jobs(self.page, SimpleNamespace(session=None), mock=True)

    def wait(self, name):
        end = time.monotonic() + 5
        while time.monotonic() < end:
            found = self.page.lists().get(name)
            if found and not found["loading"]:
                return found
            time.sleep(0.01)
        self.fail(name)

    def test_battery(self):
        b = about.battery({"DesignCapacity": 3000, "NominalChargeCapacity": 2700, "CurrentCapacity": 81, "Temperature": 3120})
        self.assertEqual((b["health"], b["charge"], b["temperature"]), (90, 81, 31.2))
        self.assertIsNone(about.battery({"DesignCapacity": 3000, "NominalChargeCapacity": 100})["health"])

    def test_a_log_line(self):
        name, image, text = b"/usr/libexec/app\0", b"/x/lib\0", b"Hello\0"
        packet = bytearray(129) + name + image + text
        struct.pack_into("<I", packet, 55, 1700000000)
        packet[68] = 0x10
        struct.pack_into("<HH", packet, 107, len(image), len(text))
        self.assertEqual(about.parse_log(bytes(packet)), {"time": 1700000000, "level": "error", "process": "app", "text": "Hello"})
        self.assertIsNone(about.parse_log(b"short"))

    def test_settings_backup_there_and_back(self):
        state.update_settings({"accent": "FF0000", "sounds": True, "udid": "SECRET", "sources": ["https://a.b/c.json"]})
        location.save_place("Home", 1, 2)
        ops.save_installed([ops.Installed(bundle_id="com.a.T", name="A", ipa_path="/x", options=ops.Options(name="N"))])
        data = settings_backup.make().encode()
        self.assertNotIn(b"SECRET", data)
        for name in ("settings.json", "places.json", "installed.json"):
            os.remove(state.path(name))
        settings_backup.restore(data)
        settings_backup.restore(data)
        self.assertEqual((more.options()["accent"], more.flag("sounds"), sources.links()), ("FF0000", True, ["https://a.b/c.json"]))
        self.assertEqual([p["name"] for p in location.places()], ["Home"])
        self.assertEqual([(e.bundle_id, e.ipa_path, e.options.name) for e in ops.installed()], [("com.a.T", "", "N")])
        for bad in (b"x", b"[]", b'{"format": "other"}'):
            with self.assertRaises(settings_backup.SettingsError):
                settings_backup.restore(bad)
        settings_backup.restore(b'{"format": "altpair-backup", "settings": {"accent": 5, "udid": "X"}, "apps": [1], "places": [{}]}')
        self.assertNotIn("udid", state.settings())

    def test_a_report_names_nobody(self):
        state.update_settings({"device_name": "Somebody's iPhone"})
        from altpair.log import line
        line("link https://x.y/z?token=abc 00008150-000000000000001E Somebody's iPhone com.a.AB12CD34EF a@b.co")
        text = report.whole("It broke for a@b.co", "connected")
        for secret in ("token=abc", "00008150", "Somebody", "AB12CD34EF", "a@b.co"):
            self.assertNotIn(secret, text)
        for _ in range(200):
            line("x" * 90)
        self.assertLessEqual(len(report.link("It broke")), report.LONGEST)

    def test_only_caches_can_be_deleted(self):
        os.makedirs(state.path("ipas"))
        for name in ("ipas/a.ipa", "accounts.json"):
            Path(state.path(name)).write_bytes(b"x")
        for bad in ("accounts.json", "", "../x", "ipas/../accounts.json"):
            with self.assertRaises(jobs.JobError, msg=bad):
                self.jobs.do_files_delete({"path": bad})
        self.jobs.do_files_delete({"path": "ipas/a.ipa"})
        self.wait("files")
        self.assertFalse(os.path.exists(state.path("ipas/a.ipa")))
        self.assertTrue(os.path.exists(state.path("accounts.json")))

    def test_unused_ipas_go_and_used_ones_stay(self):
        os.makedirs(state.path("ipas"))
        for name in ("used", "unused"):
            Path(state.path("ipas/%s.ipa" % name)).write_bytes(b"x")
        ops.save_installed([ops.Installed(bundle_id="a", name="A", ipa_path=state.path("ipas/used.ipa"))])
        self.jobs.do_ipa_delete({"file": ""})
        self.assertEqual([i["app"] for i in self.wait("ipas")["items"]], ["A"])

    def test_deactivated_apps_are_not_refreshed_and_stay_listed(self):
        ops.save_installed([ops.Installed(bundle_id="a", name="A", deactivated=True)])
        real = jobs.Jobs(web.PageState(), SimpleNamespace(session=None))
        real.refresh()
        real._thread.join(5)
        self.assertEqual(real.page_state.snapshot()["job"]["result"], "No apps to refresh.")
        self.assertEqual(len(ops.installed()), 1)

    def test_deactivating_saves_before_it_removes(self):
        ipa = os.path.join(self.home, "a.ipa")
        an_ipa(ipa)
        ops.save_installed([ops.Installed(bundle_id="a", name="A", ipa_path=ipa)])
        real = jobs.Jobs(web.PageState(), SimpleNamespace(session=None))
        order = []

        def save(session, bundle_id, name, target, *_):
            order.append("save")
            with zipfile.ZipFile(target, "w") as z:
                z.writestr(backups.ABOUT, json.dumps({"bundle_id": bundle_id}))
        with mock.patch.object(real, "device", return_value=None), mock.patch.object(backups, "save", save), \
                mock.patch.object(services, "installed_apps", return_value=[{"CFBundleIdentifier": "a"}]), \
                mock.patch.object(services, "uninstall", lambda *_: order.append("remove")):
            real.do_app_deactivate({"bundle_id": "a"})
            real._thread.join(5)
        self.assertEqual(order, ["save", "remove"])
        self.assertTrue(ops.installed()[0].deactivated)
        with mock.patch.object(real, "device", return_value=None), \
                mock.patch.object(backups, "save", side_effect=backups.BackupError("no")), \
                mock.patch.object(services, "installed_apps", return_value=[{"CFBundleIdentifier": "a"}]), \
                mock.patch.object(services, "uninstall", lambda *_: order.append("remove")):
            real.do_app_deactivate({"bundle_id": "a"})
            real._thread.join(5)
        self.assertEqual(order, ["save", "remove"])

    def test_a_deactivated_app_comes_back_with_its_data_or_goes_for_good(self):
        real = jobs.Jobs(web.PageState(), SimpleNamespace(session=None))
        data = real._saved_data("a")
        os.makedirs(os.path.dirname(data))
        with zipfile.ZipFile(data, "w") as z:
            z.writestr(backups.ABOUT, json.dumps({"bundle_id": "a"}))
        with mock.patch.object(backups, "restore", side_effect=OSError("gone")):
            self.assertIn("couldn't be put back", real.put_back("a", None))
        self.assertTrue(os.path.exists(data))
        with mock.patch.object(backups, "restore"):
            self.assertEqual(real.put_back("a", None), "Its data is back.")
        self.assertFalse(os.path.exists(data))
        self.assertEqual(real.put_back("a", None), "")
        ops.save_installed([ops.Installed(bundle_id="a", name="A", deactivated=True)])
        Path(data).write_bytes(b"x")
        with mock.patch.object(services, "uninstall", side_effect=AssertionError):
            real.remove("a")
            real._thread.join(5)
        self.assertEqual((ops.installed(), os.path.exists(data)), ([], False))

    def test_review_asks_once_for_what_is_new(self):
        path = os.path.join(self.home, "a.ipa")
        info = plistlib.dumps({"CFBundleIdentifier": "com.a", "CFBundleExecutable": "A", "CFBundleShortVersionString": "1.0",
                               "NSCameraUsageDescription": "x"})
        helpers.make_ipa(path, [("Payload/A.app/Info.plist", info, 0o644), ("Payload/A.app/A", helpers.macho(0x8000), 0o755)])
        app, release = {"bundle_id": "com.a"}, {"version": "1.0", "size": 0}
        asked = []
        self.jobs.ask = lambda title, text, options, **_: asked.append(text) or options[0]
        self.jobs.review(app, release, path)
        self.jobs.review(app, release, path)
        self.assertEqual(asked, ["It can ask for: Camera."])
        self.jobs.ask = lambda *a, **_: "Cancel"
        with self.assertRaises(jobs.JobError):
            self.jobs.review(app, dict(release, version="2.0"), path)

    def test_customize_more(self):
        path = os.path.join(self.home, "a.ipa")
        an_ipa(path, [("Payload/A.app/PlugIns/W.appex/Info.plist", plistlib.dumps({"CFBundleIdentifier": "com.a.w", "CFBundleExecutable": "W"}), 0o644),
                      ("Payload/A.app/PlugIns/W.appex/W", helpers.macho(0x8000), 0o755)])
        data = library("/usr/lib/libSystem.B.dylib")
        tweak = uploads.save("tweak", "T.dylib", len(data), io.BytesIO(data).read)
        opts = ops.Options(tweaks=[[tweak, "T.dylib"]], changes={
            "in_root": True, "use_rpath": True, "into_extensions": True, "required": True, "info_set": {"MyKey": [1, "a"]},
            "info_remove": ["CFBundleShortVersionString"]})
        ipa = bundle.Ipa(path)
        ops.customized(ipa, opts)
        self.assertIn("Payload/A.app/T.dylib", ipa.files)
        self.assertEqual(loads_of(ipa.files["Payload/A.app/A"].data)[-1], "@rpath/T.dylib")
        self.assertIn(b"@executable_path/\0", ipa.files["Payload/A.app/A"].data)
        self.assertEqual(loads_of(ipa.files["Payload/A.app/PlugIns/W.appex/W"].data)[-1], "@executable_path/../../T.dylib")
        self.assertEqual(ipa.main_app().info["MyKey"], [1, "a"])
        self.assertNotIn("CFBundleShortVersionString", ipa.main_app().info)
        out = os.path.join(self.home, "out.ipa")
        customize.pack(ipa, out)
        self.assertEqual(bundle.peek(out).id, "com.a")
        with zipfile.ZipFile(out) as z:
            self.assertEqual(z.getinfo("Payload/A.app/A").external_attr >> 16 & 0o777, 0o755)
        self.assertFalse(customize.valid({"info_set": {"CFBundleIdentifier": "x"}}))
        shared = json.dumps({"altpair-customize": {"http": True, "version": "9", "nope": 1}}).encode()
        self.assertEqual(customize.read_preset(shared), {"http": True})

    def test_capabilities_leave_out_what_a_free_team_cannot_have(self):
        self.jobs.do_capability_set({"ids": ["HEALTHKIT", "WALLET", "x"], "on": True})
        self.assertEqual(more.options()["capabilities"], ["HEALTHKIT", "WALLET"])
        self.jobs.do_capability_set({"ids": ["HEALTHKIT"], "on": False})
        self.assertEqual(more.options()["capabilities"], ["WALLET"])

    def test_keys_from_a_pem(self):
        key = crypto.rsa_generate(2048)
        pem = b"-----BEGIN PRIVATE KEY-----\n" + base64.encodebytes(crypto.rsa_to_der(key)) + b"-----END PRIVATE KEY-----\n"
        cert, found = p12.open_pem(pem)
        self.assertEqual((cert, crypto.rsa_to_der(found)), (None, crypto.rsa_to_der(key)))
        with self.assertRaises(p12.P12Error):
            p12.open_pem(b"-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----")

    def test_a_source_from_a_file(self):
        data = json.dumps({"name": "Mine", "apps": [], "news": [{"title": "Hi", "date": "2027-01-01T00:00:00", "url": "http://no"}]}).encode()
        with mock.patch.dict(sources._read, clear=True), mock.patch.dict(sources._errors, clear=True):
            sources.add_file(data)
            sources._read.clear()
            sources.load_all()
            self.assertEqual([(s["name"], s["error"]) for s in sources.overview()], [("Mine", "")])
            with mock.patch.object(sources, "_fetch", side_effect=sources.SourceError("x")):
                self.assertEqual(sources.news("https://own/x.json")[0]["url"], "")

    def test_commands_go_through_the_server(self):
        page = web.PageState(mock=True)
        from altpair.controller import PairingController
        controller = PairingController(page, mock=True)
        server, _ = web.start_server(state=page, on_action=controller)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(controller.close)
        ops.save_installed([ops.Installed(bundle_id="com.a.T", name="A", expires=int(time.time()) + 3 * 86400 + 60)])
        client = commands.Client(server.url)
        args = lambda **k: SimpleNamespace(**dict({"speed": None, "on_foot": False}, **k))
        do = lambda name, value=True, **k: commands.run(client, name, args(**dict(k, **{name: value})))
        self.assertEqual(do("apps"), "A: 3 days left")
        self.assertEqual(do("current_location"), "Using the real location.")
        do("save_place", ["Home", "45.5, 9.25"])
        self.assertEqual(do("places"), "Home: 45.50000, 9.25000")
        do("location", "home")
        self.assertEqual(do("current_location"), "45.50000, 9.25000")
        gpx = os.path.join(self.home, "r.csv")
        Path(gpx).write_text("1,2\n1.1,2\n")
        do("route", gpx, speed=100)
        self.assertTrue(client.state()["location"]["driving"])
        do("stop_route")
        do("reset_location")
        self.assertEqual(do("current_location"), "Using the real location.")
        with self.assertRaises(commands.CommandError):
            do("pairing_file")
        with self.assertRaises(commands.CommandError):
            do("remove_place", "nowhere")


class Uploads(Home):
    def test_only_known_files_are_kept(self):
        name = uploads.save("ipa", "My App.IPA", 4, io.BytesIO(b"PK..").read)
        self.assertTrue(uploads.path(name, "ipa").startswith(self.home))
        self.assertIsNone(uploads.path(name, "tweak"))
        for bad in ("../settings.json", "ipa-../../x", "", None):
            self.assertIsNone(uploads.path(bad, "ipa"))
        for kind, shown, length, data in (("ipa", "a.txt", 1, b"x"), ("nope", "a.ipa", 1, b"x"), ("ipa", "a.ipa", 0, b""),
                                          ("ipa", "a.ipa", 9, b"x"), ("p12", "a.p12", 2 << 20, b"x")):
            with self.assertRaises(uploads.UploadError):
                uploads.save(kind, shown, length, io.BytesIO(data).read)
        self.assertEqual(os.listdir(uploads.folder()), [name])


class Sources(Home):
    LINK = "https://example.com/apps.json"

    def answer(self, *versions):
        return json.dumps({"name": "Test", "apps": [
            {"bundleIdentifier": "com.a", "name": "Alpha", "developerName": "Dev",
             "versions": [{"version": v, "downloadURL": "https://x/%s.ipa" % v} for v in versions]},
            {"bundleIdentifier": "com.b", "name": "Beta", "version": "1", "downloadURL": "https://x/b.ipa"},
            {"bundleIdentifier": "com.c", "version": "1", "downloadURL": "http://x/plain.ipa"}, "junk"]}).encode()

    def test_add_search_update_skip_and_a_source_that_is_down(self):
        reply = mock.Mock(ok=True)
        reply.read.return_value = self.answer("2.0", "1.0")
        with mock.patch.object(catalog, "client", return_value=mock.Mock(get=mock.Mock(return_value=reply))):
            self.assertEqual(sources.add("altstore://source?url=" + self.LINK), "Test")
            with self.assertRaises(sources.SourceError):
                sources.add(self.LINK + "/")
        self.addCleanup(sources.remove, self.LINK)
        self.assertEqual([a["name"] for a in sources.search("", "")["apps"]], ["Alpha", "Beta"])
        self.assertEqual([a["bundle_id"] for a in sources.search(self.LINK, "dev alp")["apps"]], ["com.a"])
        app = ops.Installed(bundle_id="com.a.T", original_id="com.a", version="1.9.1", origin=self.LINK)
        self.assertEqual(sources.updates([app]), {"com.a.T": "2.0"})
        sources.skip("com.a.T", "2.0")
        self.assertEqual(sources.updates([app]), {})
        with mock.patch.object(catalog, "client", side_effect=RuntimeError("down")):
            sources.load_all()
        self.assertEqual((sources.overview()[0]["count"], sources.overview()[0]["error"]), (2, "down"))

    def test_links_and_versions(self):
        self.assertEqual(sources.normal("example.com/a"), "https://example.com/a")
        for bad in ("http://example.com", "file:///etc/passwd", "", "https://localhost/a"):
            with self.assertRaises(sources.SourceError):
                sources.normal(bad)
        self.assertTrue(sources.newer("1.10", "1.9"))
        self.assertFalse(sources.newer("1.0.0", "1"))
        self.assertFalse(sources.newer("nightly", "1"))


class Crashes(unittest.TestCase):
    def test_names_and_causes(self):
        self.assertEqual(crashes.parse_name("My-App-2027-01-01-101500.000.ips")["app"], "My-App")
        for other in ("JetsamEvent-2027-01-01-101500.ips", "../A-2027-01-01-101500.ips", "A.ips", "Retired"):
            self.assertIsNone(crashes.parse_name(other))
        said = lambda **body: crashes.explain('{"app_version":"1"}\n' + json.dumps(body))["title"]
        self.assertEqual(said(exception={"type": "EXC_BAD_ACCESS"}), "A bug in the app")
        self.assertEqual(said(termination={"namespace": "DYLD", "reasons": ["Library not loaded: x"]}), "A part of the app is missing")
        self.assertEqual(said(termination={"namespace": "FRONTBOARD", "code": 0x8BADF00D}), "It took too long to answer")
        self.assertEqual(said(exception=3, termination=[]), "iOS doesn't say why")
        self.assertIn("can't read", crashes.explain("nonsense")["title"])


class FakeContainer:
    """An app's container, as Afc shows it."""
    def __init__(self, files):
        self.links = {}
        self.files, self.folders = dict(files), {"/Documents", "/Library", "/Documents/Empty"}
        for f in files:
            while "/" in f[1:]:
                f = f.rsplit("/", 1)[0]
                self.folders.add(f)

    def read_dir(self, path):
        names = [p for p in set(self.files) | self.folders | set(self.links) if p.rsplit("/", 1)[0] == path]
        return [p.rsplit("/", 1)[1] for p in names]

    def info(self, path):
        if path in self.folders:
            return {"st_ifmt": "S_IFDIR"}
        if path in self.links:
            return {"st_ifmt": "S_IFLNK", "LinkTarget": self.links[path]}
        if path not in self.files:
            raise services.ServiceError("AFC error 8 (operation 0xA)")
        return {"st_ifmt": "S_IFREG", "st_size": str(len(self.files[path])), "st_mtime": "1"}

    def link(self, target, path):
        self.links[path] = target

    def read_file(self, path, limit):
        if path not in self.files:
            raise services.ServiceError("AFC error 8 (operation 0xD)")
        return self.files[path][:limit]

    def copy_file(self, path, out):
        out.write(self.files[path])
        return len(self.files[path])

    def mkdir(self, path):
        self.folders.add(path)

    def write_file(self, path, f, total):
        self.files[path] = f.read(total)

    def close(self):
        pass


class Backups(Home):
    def test_there_and_back(self):
        files = {"/Documents/a/save.dat": b"1" * 5000, "/Library/Preferences/p.plist": b"x", "/Library/Caches/c": b"no"}
        path = os.path.join(self.home, "b.zip")
        with mock.patch.object(services, "app_container", return_value=FakeContainer(files)):
            self.assertEqual(backups.save(None, "com.a", "Alpha", path), (2, 5001))
        new = FakeContainer({})
        with mock.patch.object(services, "app_container", return_value=new):
            backups.restore(None, "com.a", path)
        del files["/Library/Caches/c"]
        self.assertEqual(new.files, files)
        self.assertIn("/Documents/Empty", new.folders)

    def test_nothing_is_saved_unless_all_of_it_is(self):
        files = {"/Documents/a": b"12345", "/Library/altload-signin.json": b"password"}
        path = os.path.join(self.home, "b.zip")

        class Short(FakeContainer):
            def copy_file(self, path, out):
                out.write(b"1")
                return 1

        class Busy(FakeContainer):
            def copy_file(self, path, out):
                size = super().copy_file(path, out)
                self.files[path] += b"more"
                return size

        class Unreadable(FakeContainer):
            def read_dir(self, path):
                if path == "/Documents":
                    raise services.ServiceError("AFC error 10 (operation 0x3)")
                return super().read_dir(path)
        for kind in (Short, Busy, Unreadable):
            with mock.patch.object(services, "app_container", return_value=kind(files)), \
                    self.assertRaises((backups.BackupError, services.ServiceError), msg=kind.__name__):
                backups.save(None, "com.a", "A", path)
            self.assertEqual([n for n in os.listdir(self.home) if n.startswith("b.zip")], [])
        good = FakeContainer(files)
        good.links["/Library/current"] = "Preferences"
        with mock.patch.object(services, "app_container", return_value=good):
            backups.save(None, "com.a", "A", path)
        self.assertNotIn(b"password", b"".join(zipfile.ZipFile(path).read(n) for n in zipfile.ZipFile(path).namelist()))
        new = FakeContainer({})
        with mock.patch.object(services, "app_container", return_value=new):
            backups.restore(None, "com.a", path)
        self.assertEqual(new.links, {"/Library/current": "Preferences"})

    def test_a_backup_cannot_write_elsewhere(self):
        for name in ("../x", "Documents/../../x", "SystemData/x"):
            path = os.path.join(self.home, "b.zip")
            with zipfile.ZipFile(path, "w") as z:
                z.writestr(backups.ABOUT, '{"bundle_id":"com.a"}')
                z.writestr(name, b"x")
            new = FakeContainer({})
            with mock.patch.object(services, "app_container", return_value=new), self.assertRaises(backups.BackupError):
                backups.restore(None, "com.a", path)
            self.assertEqual(new.files, {})


class FakePortal:
    """Apple's developer portal and the iPhone, as far as an install asks them."""
    made, memory = [], []

    def __init__(self, *_):
        pass

    def certificate(self, team):
        return SimpleNamespace(der=b"leaf", key=IDENTITY.key, serial="AB", machine_id="M")

    def ensure_device(self, *_):
        pass

    def app_ids(self, team):
        return [SimpleNamespace(id=i, identifier=i, name=i, expires=0, features={}) for i in self.made]

    def add_app_id(self, team, identifier, name):
        self.made.append(identifier)
        return SimpleNamespace(id=identifier, identifier=identifier, name=name, expires=0, features={})

    def add_increased_memory(self, team, app):
        self.memory.append(app.identifier)

    def profile(self, team, app):
        import datetime
        return b"cms" + plistlib.dumps({
            "Entitlements": {"application-identifier": "TEAMID1234." + app.identifier, ops.INCREASED_MEMORY: True},
            "DeveloperCertificates": [b"leaf"],
            "ExpirationDate": datetime.datetime(2030, 1, 1)}) + b"end"


IDENTITY = None


class AppleIDs(Home):
    def old_altpair(self):
        """What altpair 3.3.0 left, signed in, with one app of this team and one of another."""
        state.write_private(state.path("account.plist"), plistlib.dumps({"email": "one@example.com"}))
        state.write_private(state.path("signing-key.der"), b"key")
        state.write_private(state.path("anisette-server"), "https://a.test")
        state.write_private(state.path("anisette-a.test-12345678.plist"), b"identity")
        state.write_private(state.path("teams.json"), json.dumps(
            {hashlib.sha256(b"one@example.com").hexdigest(): {"id": "T1"}}))
        ops.save_installed([ops.Installed(bundle_id="a.T1", team="T1"), ops.Installed(bundle_id="b.T0", team="T0")])

    def signed_in(self, email):
        gsa.Account(email).save()
        accounts.add(email)

    def test_who_was_signed_in_stays_signed_in(self):
        self.old_altpair()
        self.assertEqual((accounts.emails(), accounts.default()), (["one@example.com"], "one@example.com"))
        self.assertEqual(gsa.Account.load().email, "one@example.com")
        folder = accounts.folder("one@example.com")
        self.assertEqual(sorted(os.listdir(folder)), [
            "account.plist", "anisette-a.test-12345678.plist", "anisette-server", "signing-key.der"])
        self.assertIsNone(state.read_bytes("signing-key.der"))
        self.assertEqual([e.apple_id for e in ops.installed()], ["one@example.com", ""])

    def test_several_the_checked_one_and_forgetting(self):
        self.signed_in("one@example.com")
        self.signed_in("two@example.com")
        self.assertEqual(accounts.default(), "two@example.com")
        self.assertTrue(accounts.use("ONE@example.com"))
        self.assertFalse(accounts.use("nobody@example.com"))
        state.write_private(os.path.join(accounts.folder("one@example.com"), "signing-key.der"), b"key")
        accounts.forget("one@example.com")
        self.assertEqual((accounts.emails(), accounts.default()), (["two@example.com"], "two@example.com"))
        self.assertIsNone(gsa.Account.load("one@example.com"))
        self.assertEqual(os.listdir(accounts.folder("one@example.com")), ["signing-key.der"])

    def test_each_has_its_own_key_and_identity(self):
        adv = {"client_info": "<Mac1,1> <Mac OS X;26.6;25F84>", "user_agent": ""}
        identities = []
        for email in ("one@example.com", "two@example.com"):
            identity = anisette.Anisette.for_claim("https://a.test", adv, anisette.ADVERTISED, accounts.folder(email))
            identity.adi_pb = b"made up"
            identity._save()
            identities.append(identity.serial())
        self.assertNotEqual(*identities)
        again = anisette.Anisette.for_claim("https://a.test", adv, anisette.ADVERTISED,
                                            accounts.folder("one@example.com"))
        self.assertEqual(again.serial(), identities[0])
        with mock.patch.object(crypto, "rsa_generate", side_effect=["first", "second"]), \
                mock.patch.object(crypto, "rsa_to_der", str.encode), \
                mock.patch.object(crypto, "rsa_from_der", bytes.decode):
            keys = [portal.Portal(None, gsa.Account(e))._own_key("T")
                    for e in ("one@example.com", "two@example.com", "one@example.com")]
        self.assertEqual(keys, ["first", "second", "first"])


class Anisette(Home):
    ADV = {"client_info": "<Mac1,1> <Mac OS X;26.6;25F84>", "user_agent": "akd/1.0"}

    def identity(self):
        return anisette.Anisette.for_claim("https://a.test", self.ADV, anisette.ADVERTISED, self.home)

    def test_without_a_client_config_nothing_changes(self):
        identity = self.identity()
        kind = hashlib.sha256(self.ADV["client_info"].encode()).hexdigest()[:8]
        self.assertTrue(identity.state_path().endswith("anisette-a.test-%s.plist" % kind))
        headers = anisette.Headers("m", "o", "r", "d")
        self.assertEqual(set(headers.cpd()) - {k for k, _ in headers.pairs()},
                         {"bootstrap", "icscrec", "loc", "pbe", "prkgen", "svct"})
        self.assertEqual(client_config.extra_headers(), [])

    def test_client_config_values_are_sent_and_are_another_device(self):
        before = self.identity()
        self.assertFalse(client_config.save({"customLocale": "tr_TR"}))
        self.assertEqual(self.identity().state_path(), before.state_path())
        self.assertTrue(client_config.save({"customSerialNumber": "C02X", "customLocale": "tr_TR"}))
        after = self.identity()
        self.assertNotEqual(after.state_path(), before.state_path())
        self.assertEqual(after.serial(), "C02X")
        cpd = anisette.Headers("m", "o", "r", "d").cpd()
        self.assertEqual((cpd["loc"], cpd["X-Apple-Locale"]), ("tr_TR", "tr_TR"))
        client_config.save({})
        self.assertEqual(self.identity().state_path(), before.state_path())

    def test_client_config_files(self):
        self.assertEqual(client_config.parse(b'{"client_info":"<x>","serialNumber":"C02000000000","other":1}'),
                         {"clientInfo": "<x>"})
        for bad in (b"[]", b"{}", b"nonsense"):
            with self.assertRaises(client_config.ConfigError):
                client_config.parse(bad)
        with self.assertRaises(client_config.ConfigError):
            client_config.save({"userAgent": "a\r\nb"})
        self.assertIn("userAgent", client_config.parse(client_config.export_text().encode()))

    def test_a_saved_session_needs_the_device_it_was_made_as(self):
        gsa.Account("one@example.com").save()
        accounts.add("one@example.com")
        client_config.save({"customDeviceID": "OTHER"})
        with self.assertRaises(gsa.SessionEnded):
            gsa.resume()

    def test_choosing_and_resetting(self):
        anisette_settings.choose("https://own.test/")
        self.assertEqual(anisette_settings.chosen(), "https://own.test")
        for bad in ("own.test", "ftp://own.test", "https://a b"):
            with self.assertRaises(ValueError):
                anisette_settings.choose(bad)
        anisette_settings.choose("auto")
        self.assertEqual(anisette_settings.chosen(), "auto")
        gsa.Account("one@example.com").save()
        accounts.add("one@example.com")
        key = os.path.join(accounts.folder("one@example.com"), "signing-key.der")
        state.write_private(key, b"key")
        self.identity()._save()
        state.write_private(os.path.join(accounts.folder("one@example.com"), "anisette-server"), "x")
        anisette_settings.reset()
        self.assertEqual(accounts.emails(), [])
        self.assertEqual(os.listdir(accounts.folder("one@example.com")), ["signing-key.der"])
        self.assertFalse([n for n in os.listdir(self.home) if n.startswith("anisette-")])


class CertificateImport(Home):
    def run_import(self, listed, password="pw"):
        identity = helpers.identity()[0]
        data = p12.pkcs12(identity.leaf, identity.key, "pw", "altpair")
        upload = uploads.save("p12", "c.p12", len(data), io.BytesIO(data).read)
        page = web.PageState()
        account = SimpleNamespace(email="one@example.com")
        signin = SimpleNamespace(session=lambda: (None, account, SimpleNamespace(id="T")))
        runner = jobs.Jobs(page, signin)
        certificates = [{"certContent": identity.leaf, "serialNumber": "AB"}] if listed else []
        with mock.patch.object(portal.Portal, "certificates", lambda self, team: certificates):
            self.assertTrue(runner.import_certificate(upload, password))
            runner._thread.join(30)
        self.assertIsNone(uploads.path(upload, "p12"))
        return page.snapshot()["job"]["ok"], portal.load_key("one@example.com")

    def test_only_a_listed_certificate_is_taken(self):
        for listed, password in ((False, "pw"), (True, "wrong")):
            self.assertEqual(self.run_import(listed, password), (False, None))
        ok, key = self.run_import(True)
        self.assertTrue(ok)
        self.assertIsNotNone(key)


class Connections(Home):
    def record(self):
        """A lockdown record as a computer makes one, of made-up keys."""
        identity = helpers.identity()[0]
        pem = lambda kind, der: ("-----BEGIN %s-----\n%s-----END %s-----\n" % (
            kind, base64.encodebytes(der).decode(), kind)).encode()
        cert = pem("CERTIFICATE", identity.leaf)
        return {"DeviceCertificate": cert, "HostCertificate": cert,
                "HostPrivateKey": pem("RSA PRIVATE KEY", crypto.rsa_to_der(identity.key)),
                "RootCertificate": cert, "HostID": "H", "SystemBUID": "B", "UDID": "U"}

    def remote(self):
        seed = os.urandom(32)
        return {"private_key": seed, "public_key": crypto.ed25519_public(seed), "identifier": "ID"}

    def test_import_keeps_what_the_file_holds(self):
        self.assertFalse(imported.paired())
        imported.save(plistlib.dumps(self.remote()))
        self.assertIsNone(lockdown.load())
        first = flow.load_record().host
        imported.save(plistlib.dumps(self.record()))
        self.assertEqual(flow.load_record().host.alt_irk, first.alt_irk)
        self.assertEqual(lockdown.load()["HostID"], "H")
        self.assertFalse([n for n in os.listdir(self.home) if n.startswith(".tls-")])

    def test_a_bad_file_changes_nothing(self):
        imported.save(plistlib.dumps(self.remote()))
        before = state.read_bytes("pairing.plist")
        broken = dict(self.record(), HostPrivateKey=b"nonsense")
        for data, error in ((b"", imported.ImportError_), (b"text", imported.ImportError_),
                            (plistlib.dumps({"identifier": "x"}), imported.ImportError_),
                            (plistlib.dumps(broken), lockdown.LockdownError)):
            with self.assertRaises(error):
                imported.save(data)
        with self.assertRaisesRegex(imported.ImportError_, "missing HostCertificate"):
            imported.parse(plistlib.dumps({k: v for k, v in self.record().items() if k != "HostCertificate"}))
        self.assertEqual(state.read_bytes("pairing.plist"), before)
        self.assertIsNone(lockdown.load())

    def test_apps_get_the_record_their_ios_reads(self):
        imported.save(plistlib.dumps(dict(self.record(), **self.remote())))
        for major, has_lockdown in ((18, True), (27, False)):
            with mock.patch.object(imported, "ios_major", return_value=major):
                given = imported.for_apps()
            self.assertEqual(b"HostID" in given.legacy, has_lockdown, major)
            self.assertNotIn(b"HostID", given.remote_only_xml())

    def test_the_way_in_with_a_lockdown_record(self):
        """StartSession, TLS, StartService and the service's own TLS, against a
        stand-in lockdownd."""
        record = self.record()
        server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.set_ciphers("DEFAULT:@SECLEVEL=0")
        pem = os.path.join(self.home, "server.pem")
        state.write_private(pem, record["HostCertificate"] + record["HostPrivateKey"])
        server.load_cert_chain(pem)
        listeners = [socket.create_server(("127.0.0.1", 0)) for _ in range(2)]
        for listener in listeners:
            self.addCleanup(listener.close)
        front, service = [s.getsockname()[1] for s in listeners]

        def read(conn):
            def exact(n):
                data = b""
                while len(data) < n:
                    data += conn.recv(n - len(data))
                return data
            return plistlib.loads(exact(struct.unpack(">I", exact(4))[0]))

        def reply(conn, value):
            body = plistlib.dumps(value)
            conn.sendall(struct.pack(">I", len(body)) + body)

        def serve():
            conn, _ = listeners[0].accept()
            self.assertEqual(read(conn)["Request"], "StartSession")
            reply(conn, {"EnableSessionSSL": True})
            secure = server.wrap_socket(conn, server_side=True)
            self.assertEqual(read(secure)["Service"], lockdown.CORE_DEVICE_PROXY)
            reply(secure, {"Port": service, "EnableServiceSSL": True})
            conn, _ = listeners[1].accept()
            with server.wrap_socket(conn, server_side=True) as inner:
                inner.sendall(inner.recv(100)[::-1])
            secure.close()

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        way = lockdown.Way(record, "127.0.0.1", False)
        stream, sock = lockdown.start_service(way, lockdown.CORE_DEVICE_PROXY, front)
        stream.write(b"hello")
        self.assertEqual(stream.read_exact(5), b"olleh")
        sock.close()
        thread.join(5)

    @unittest.skipUnless(sys.platform == "darwin" and lockdown.local_address(), "needs a network")
    def test_the_socket_with_no_vpn_comes_from_our_own_address(self):
        address = lockdown.local_address()
        with socket.create_server((address, 0)) as listener:
            client = lockdown.connect_own(address, listener.getsockname()[1])
            conn, source = listener.accept()
            self.assertEqual(source[0], address)
            conn.close()
            client.close()

    def test_no_vpn_first_then_the_vpn(self):
        imported.save(plistlib.dumps(dict(self.record(), **self.remote())))
        tried, broken = [], {"direct"}

        def open_one(record, where):
            kind = "remote" if isinstance(where, tuple) else "direct" if where.direct else "vpn lockdown"
            tried.append(kind)
            if kind in broken:
                raise session_mod.OpenError(kind)
            return kind

        lockdown.note(None, True)
        with mock.patch.object(session_mod, "Session", open_one), \
                mock.patch.object(session_mod, "route", return_value=None), \
                mock.patch.object(session_mod, "endpoint", return_value=("10.7.0.1", 49152)), \
                mock.patch.object(lockdown, "local_address", return_value="192.0.2.1"):
            self.assertEqual(session_mod.open_session(), "remote")
            # It failed from this address: not asked again until the network changes.
            broken.add("remote")
            self.assertEqual(session_mod.open_session(), "vpn lockdown")
        self.assertEqual(tried, ["direct", "remote", "remote", "vpn lockdown"])

    def test_which_disk_image_and_what_apple_signs(self):
        self.assertEqual([mounter.needed({"OSVersion": v}) for v in ("17.4", "26.3.1", "26.4", "27.0", "")],
                         [True, True, False, False, False])
        manifest = {"BuildIdentities": [{"ApBoardID": "0x08", "ApChipID": "0x8101", "Manifest": {
            "LoadableTrustCache": {"Digest": b"d", "Trusted": True, "Info": {"RestoreRequestRules": [
                {"Conditions": {"ApRawProductionMode": True}, "Actions": {"EPRO": True}},
                {"Conditions": {"ApInRomDFU": True}, "Actions": {"ESEC": True}}]}},
            "Untrusted": {"Info": {}}}}]}
        asked = mounter.tss_request(manifest, {"BoardId": 8, "ChipID": 0x8101, "Ap,OSLongVersion": "1"},
                                    b"n", 7)
        self.assertEqual(asked["LoadableTrustCache"], {"Digest": b"d", "Trusted": True, "EPRO": True})
        self.assertNotIn("Untrusted", asked)
        self.assertEqual((asked["ApECID"], asked["Ap,OSLongVersion"]), (7, "1"))
        with self.assertRaises(mounter.MountError):
            mounter.tss_request(manifest, {"BoardId": 9, "ChipID": 1}, b"n", 7)

    def test_mobile_data_needs_airplane_mode_and_a_job_to_ask(self):
        runner = jobs.Jobs(web.PageState(), None)
        with self.assertRaisesRegex(jobs.JobError, "only connect while you're using it"):
            mobile_data.connect(runner, lambda airplane: None)
        steps, cellular = [], [False]
        opened = SimpleNamespace(close=lambda: None)

        def ask(title, message, options, until=None):
            steps.append(title)
            cellular[0] = title == "Turn off Airplane Mode"
            self.assertTrue(until())

        runner.ask, runner.in_job, runner.step = ask, lambda: True, lambda *a: None
        with mock.patch.object(netinfo, "cellular_up", lambda: cellular[0]), \
                mock.patch.object(session_mod, "looped", return_value=True), \
                mock.patch.object(mobile_data.time, "sleep"):
            self.assertIs(mobile_data.connect(runner, lambda airplane: opened), opened)
        self.assertEqual(steps, ["Turn on Airplane Mode", "Turn off Airplane Mode"])


class WholeInstall(Home):
    """Jobs as on an iPhone, with only Apple and the device made up."""

    def setUp(self):
        global IDENTITY
        super().setUp()
        IDENTITY = IDENTITY or helpers.identity()[0]
        FakePortal.made, FakePortal.memory = [], []
        self.sent, self.on_device = [], []
        self.page = web.PageState()
        self.jobs = jobs.Jobs(self.page, SimpleNamespace(password=lambda email=None: ""))
        team = SimpleNamespace(id="TEAMID1234", free=True)
        self.asked = []

        def job(email="", pause=True):
            self.asked.append(email)
            account = SimpleNamespace(email=email or "one@example.com")
            return jobs.Job(SimpleNamespace(udid="U"), (None, account), team, "U", "iPhone")
        self.jobs.job = job

        def install(session, path, status):
            with zipfile.ZipFile(path) as z:
                info = plistlib.loads(z.read("Payload/A.app/Info.plist"))
            self.sent.append(info)
            self.on_device.append(info["CFBundleIdentifier"])
        info = ops.der.cert_info(IDENTITY.leaf)
        for target, name, value in (
                (ops.portal_mod, "Portal", FakePortal), (services, "install", install), (ops, "chain_for", lambda i: []),
                (ops, "device_ids", lambda s: list(self.on_device)), (ops.der, "cert_info", lambda d: info),
                (services, "install_profile", lambda s, p: None)):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        with open(os.path.join(self.home, "a.ipa"), "wb") as f:
            self.ipa = f.name
        an_ipa(self.ipa)

    def finish(self, started=True):
        self.assertTrue(started)
        self.jobs._thread.join(60)
        job = self.page.snapshot()["job"]
        self.assertTrue(job["ok"], job["result"])
        return job

    def test_install_twice_refresh_and_sign_again(self):
        self.finish(self.jobs.install_file(self.ipa, False, {"name": "New", "increased_memory": True}))
        self.finish(self.jobs.install_file(self.ipa, False, {"identifier": "com.second"}))
        self.assertEqual([i["CFBundleIdentifier"] for i in self.sent], ["com.a.TEAMID1234", "com.second.TEAMID1234"])
        self.assertEqual(self.sent[0]["CFBundleDisplayName"], "New")
        self.assertEqual(FakePortal.memory, ["com.a.TEAMID1234"])
        self.assertEqual([e.name for e in ops.installed()], ["New", "A"])

        job = self.finish(self.jobs.refresh())
        self.assertEqual([a["state"] for a in job["apps"]], ["done", "done"])
        self.assertEqual(len(self.sent), 2, "new profiles were enough")

        entries = ops.installed()
        for e in entries:
            e.cert_serial = "OTHER"
        ops.save_installed(entries)
        self.finish(self.jobs.refresh())
        self.assertEqual(len(self.sent), 4, "another certificate needs the whole app")
        self.assertEqual({i["CFBundleIdentifier"]: i.get("CFBundleDisplayName") for i in self.sent[2:]},
                         {"com.a.TEAMID1234": "New", "com.second.TEAMID1234": None})
        self.assertEqual(len(ops.installed()), 2)
        from altpair import history
        self.assertEqual([h["ok"] for h in history.entries()], [True] * 4)

    def test_each_app_is_refreshed_by_the_apple_id_that_signed_it(self):
        self.finish(self.jobs.install_file(self.ipa, False, {}))
        self.finish(self.jobs.install_file(self.ipa, False, {"identifier": "com.second"}))
        entries = ops.installed()
        entries[1].apple_id = "two@example.com"
        ops.save_installed(entries)
        self.asked.clear()
        self.finish(self.jobs.refresh())
        self.assertEqual(sorted(self.asked), ["one@example.com", "two@example.com"])
        self.assertEqual({e.apple_id for e in ops.installed()}, {"one@example.com", "two@example.com"})

    def test_from_a_source_and_with_jit_known(self):
        link = "https://example.com/apps.json"
        sources._read[link] = {"name": "S", "apps": [{"bundle_id": "com.a", "name": "Alpha", "versions": [
            {"version": "1.0", "url": "https://x/a.ipa", "sha256": ""}]}]}
        self.addCleanup(sources._read.clear)
        with mock.patch.object(catalog, "download", return_value=self.ipa):
            state.update_settings({"review": False})
            self.finish(self.jobs.install_from_source(link, "com.a", "", False, {}))
        e = ops.installed()[0]
        self.assertEqual((e.origin, e.original_id, e.jit_read), (link, "com.a", True))
        with self.assertRaises(jobs.JobError):
            self.jobs.install_from_source(link, "com.gone")


class Words(unittest.TestCase):
    def test_errors_say_what_helps(self):
        self.assertTrue(jobs.Jobs._words(RuntimeError("x 0xe8008018 y")).startswith("Apple revoked the certificate"))
        self.assertEqual(jobs.Jobs._words(RuntimeError("other")), "Other")

    def test_options_from_the_page(self):
        ok = lambda o: web._valid_action({"action": "app.install", "key": "x", "options": o})
        self.assertTrue(ok({"name": "A", "tweaks": [["tweak-1", "a.dylib"]], "main_profile": False}))
        for bad in ({"copy": "x"}, {"name": 3}, {"tweaks": "a"}, {"tweaks": [["a"]]}, [], {"name": "x" * 61}):
            self.assertFalse(ok(bad), bad)
        self.assertTrue(web._valid_action({"action": "app.install", "key": "x"}))
        self.assertFalse(web._valid_action({"action": "app.install"}))


if __name__ == "__main__":
    unittest.main()
