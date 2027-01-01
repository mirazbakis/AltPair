"""Customize, tweaks, a certificate of one's own, sources, crash reports, backups and uploads."""

import io
import json
import os
import plistlib
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent / "engine"))

import helpers  # noqa: E402
from altpair import backups, catalog, crashes, customize, install_ops as ops, jobs, sources, state, uploads, web  # noqa: E402
from altpair.device import services  # noqa: E402
from altpair.sign import bundle, codesign  # noqa: E402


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
        self.files, self.folders = dict(files), {"/Documents", "/Library", "/Documents/Empty"}
        for f in files:
            while "/" in f[1:]:
                f = f.rsplit("/", 1)[0]
                self.folders.add(f)

    def read_dir(self, path):
        names = [p for p in set(self.files) | self.folders if p.rsplit("/", 1)[0] == path]
        return [p.rsplit("/", 1)[1] for p in names]

    def info(self, path):
        return {"st_ifmt": "S_IFDIR" if path in self.folders else "S_IFREG"}

    def copy_file(self, path, out):
        out.write(self.files[path])
        return len(self.files[path])

    def mkdir(self, path):
        self.folders.add(path)

    def write_file(self, path, f, total):
        self.files[path] = f.read()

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


class WholeInstall(Home):
    """Jobs as on an iPhone, with only Apple and the device made up."""

    def setUp(self):
        global IDENTITY
        super().setUp()
        IDENTITY = IDENTITY or helpers.identity()[0]
        FakePortal.made, FakePortal.memory = [], []
        self.sent, self.on_device = [], []
        self.page = web.PageState()
        self.jobs = jobs.Jobs(self.page, SimpleNamespace(password=lambda: ""))
        team = SimpleNamespace(id="TEAMID1234", free=True)
        self.jobs.job = lambda: jobs.Job(SimpleNamespace(udid="U"), (None, None), team, "U", "iPhone")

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

    def test_from_a_source_and_with_jit_known(self):
        link = "https://example.com/apps.json"
        sources._read[link] = {"name": "S", "apps": [{"bundle_id": "com.a", "name": "Alpha", "versions": [
            {"version": "1.0", "url": "https://x/a.ipa", "sha256": ""}]}]}
        self.addCleanup(sources._read.clear)
        with mock.patch.object(catalog, "download", return_value=self.ipa):
            self.finish(self.jobs.install_from_source(link, "com.a", "", False, {}))
        e = ops.installed()[0]
        self.assertEqual((e.origin, e.original_id, e.jit_read), (link, "com.a", True))
        with self.assertRaises(jobs.JobError):
            self.jobs.install_from_source(link, "com.gone")


class Words(unittest.TestCase):
    def test_errors_say_what_helps(self):
        self.assertTrue(jobs.Jobs._words(RuntimeError("x 0xe8008018 y")).startswith("The certificate was revoked."))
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
