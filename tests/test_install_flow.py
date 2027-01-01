# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""The app list, the sign-in handover and the install job, without a device."""

import json
import os
import struct
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from altpair import catalog, handover, updates  # noqa: E402


def executable(text_offset=0x4000, commands=()):
    """A thin arm64 Mach-O: header, one __TEXT segment with a section at
    `text_offset`, and the given extra commands."""
    seg = struct.pack("<II16sQQQQiiII", handover.LC_SEGMENT_64, 72 + 80, b"__TEXT", 0, 0x8000, 0, 0x8000,
                      5, 5, 1, 0)
    section = struct.pack("<16s16sQQIIIIIIII", b"__text", b"__TEXT", 0, 0x100, text_offset, 0, 0, 0, 0, 0, 0, 0)
    body = seg + section + b"".join(commands)
    header = struct.pack("<IiiIIIII", handover.MH_MAGIC_64, 0x0100000C, 0, 2, 1 + len(commands), len(body), 0, 0)
    data = header + body
    return data + b"\0" * (text_offset - len(data)) + b"\xAA" * 16


class Handover(unittest.TestCase):
    def test_only_the_stores_take_a_sign_in(self):
        for bid in ("com.rileytestut.AltStore", "com.rileytestut.AltStore.Beta.ABCDE12345",
                    "com.SideStore.SideStore.ABCDE12345", "com.kdt.livecontainer.ABCDE12345"):
            self.assertIsNotNone(handover.taker(bid)[0], bid)
        self.assertEqual(handover.taker("com.kdt.livecontainer.X")[1], "Documents/SideStore/")
        self.assertEqual(handover.taker("com.mirazbakis.AltLoad.ABCDE12345"), (None, ""))
        self.assertIsNone(handover.taker("com.rileytestut.AltStoreX"))
        self.assertIsNone(handover.taker("com.utmapp.UTM"))

    def test_the_library_is_added_once_and_only_where_there_is_room(self):
        path = "@executable_path/Frameworks/" + handover.LIBRARY_NAME
        data, added = handover.add_library(executable(), path)
        self.assertTrue(added)
        self.assertEqual(struct.unpack_from("<I", data, 16)[0], 2)
        self.assertIn(path.encode(), data)
        self.assertTrue(data.endswith(b"\xAA" * 16), "the code after the commands is untouched")
        again, added = handover.add_library(data, path)
        self.assertFalse(added)
        self.assertEqual(again, data)
        with self.assertRaises(handover.HandoverError):
            handover.add_library(executable(text_offset=32 + 72 + 80 + 8), path)

    def test_a_fat_executable_gets_it_in_each_slice(self):
        thin = executable()
        offset = 0x4000
        fat = struct.pack(">II", handover.FAT_MAGIC, 2)
        fat += struct.pack(">iiIII", 0x0100000C, 0, offset, len(thin), 14)
        fat += struct.pack(">iiIII", 0x0100000C, 1, offset * 3, len(thin), 14)
        fat += b"\0" * (offset - len(fat)) + thin + b"\0" * (offset * 2 - len(thin)) + thin
        data, added = handover.add_library(fat, "@rpath/x.dylib")
        self.assertTrue(added)
        self.assertEqual(data.count(b"@rpath/x.dylib"), 2)

    def test_the_payload_goes_where_the_app_looks(self):
        given = {"service": "com.SideStore.SideStore", "email": "a@example.invalid"}
        path, data = handover.payload("com.kdt.livecontainer.T", given)
        self.assertEqual(path, "/Documents/SideStore/Library/altload-signin.json")
        self.assertEqual(json.loads(data), given)
        self.assertEqual(handover.payload("com.SideStore.SideStore.T", given)[0], "/Library/altload-signin.json")

    def gathered(self, bundle_id, password="pw"):
        from types import SimpleNamespace as Some
        gs = Some(anisette=Some(keychain_id=b"k" * 16, adi_pb=b"pb", via="https://ani3.stikstore.app",
                                serial=lambda: "C1"))
        account = Some(email="a@example.invalid", xcode_token="token", adsid="000", first_name="A", last_name="B")
        team = Some(id="TEAM123456", name="A B", kind="Individual", free=True)
        return handover.gather(bundle_id, gs, account, team, None, password, {"personId": "P1"})

    def test_sidestore_gets_the_whole_sign_in(self):
        given = self.gathered("com.SideStore.SideStore.T", password="")
        self.assertEqual((given["token"], given["adsid"], given["password"]), ("token", "000", None))
        self.assertEqual((given["team"]["type"], given["person"]["id"]), (1, "P1"))
        self.assertEqual(given["settings"]["menuAnisetteURL"], handover.SIDESTORE_FALLBACK)

    def test_altstore_gets_no_token(self):
        given = self.gathered("com.rileytestut.AltStore.T")
        self.assertNotIn("token", given)
        self.assertEqual(given["password"], "pw")
        self.assertEqual(given["team"]["id"], "TEAM123456")

    def test_updates_are_told_apart(self):
        url = "https://github.com/mirazbakis/AltPair/releases/download/v%s/altpair.zip"
        self.assertIn("3.10.0 is available", updates.message(url % "3.10.0", "b", "a", "3.9.0"))
        self.assertIn("updated since your last install", updates.message(url % "3.1.0", "b", "a", "3.1.0"))
        self.assertEqual(updates.message(url % "3.1.0", "a", "a", "3.1.0"), "")
        self.assertEqual(updates.message(url % "3.1.0", "b", "", "3.1.0"), "")
        self.assertEqual(updates.message(url % "3.0.0", "b", "a", "3.1.0"), "")

    def test_the_library_ships_with_altpair(self):
        self.assertEqual(handover.library()[:4], struct.pack("<I", handover.MH_MAGIC_64))


class Catalog(unittest.TestCase):
    def test_every_app_has_a_fixed_build_last(self):
        keys = [a["key"] for a in catalog.APPS]
        self.assertEqual(keys[0], "altload", "AltLoad comes first")
        self.assertEqual(len(keys), len(set(keys)))
        for a in catalog.APPS:
            self.assertEqual(a["feeds"][-1][0], "pinned", a["key"])
        self.assertIsNone(catalog.find("nope"))
        self.assertEqual(catalog.find(" SideStore ")["name"], "SideStore")

    def test_reads_an_altstore_source(self):
        source = {"apps": [
            {"bundleIdentifier": "com.other", "versions": [{"version": "9", "downloadURL": "https://x/o.ipa"}]},
            {"bundleIdentifier": "com.rileytestut.AltStore", "versions": [
                {"version": "2.3", "downloadURL": "https://x/new.ipa"},
                {"version": "2.2", "downloadURL": "https://x/old.ipa"}]},
            {"bundleIdentifier": "com.husk.app", "version": "3.3", "downloadURL": "https://x/husk.ipa"}]}
        self.assertEqual(catalog.from_source(source, "com.rileytestut.AltStore")["url"], "https://x/new.ipa")
        self.assertEqual(catalog.from_source(source, "com.husk.app")["version"], "3.3")
        self.assertIsNone(catalog.from_source(source, "com.rileytestut.AltStore.Beta"))
        self.assertIsNone(catalog.from_source({}, "com.x"))

    def test_reads_github_releases_and_nightlies(self):
        release = {"tag_name": "v5.0.8", "assets": [
            {"name": "UTM.dmg", "browser_download_url": "https://x/UTM.dmg"},
            {"name": "UTM.ipa", "browser_download_url": "https://x/UTM.ipa", "updated_at": "2026-11-02T10:00:00Z"}]}
        self.assertEqual(catalog.from_release(release, lambda n: n == "UTM.ipa")["version"], "5.0.8")
        self.assertIsNone(catalog.from_release(release, lambda n: n == "SideStore.ipa"))
        self.assertEqual(catalog.from_nightly(release, "UTM.ipa")["version"], "Nightly 2026-11-02")

    def test_a_dead_feed_falls_through_to_the_next(self):
        app = {"key": "t", "name": "T", "bundle_id": "com.t", "feeds": [("source", "a"), ("pinned", "1", "https://x")]}
        calls = []

        def feed(a, f):
            calls.append(f[0])
            if f[0] == "source":
                raise RuntimeError("down")
            return {"version": "1", "url": "https://x", "sha256": ""}
        with mock.patch.object(catalog, "_from_feed", feed):
            self.assertEqual(catalog.latest(app)["url"], "https://x")
        self.assertEqual(calls, ["source", "pinned"])
        with mock.patch.object(catalog, "_from_feed", side_effect=RuntimeError("down")):
            with self.assertRaises(RuntimeError):
                catalog.latest(app)


class Jobs(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        patcher = mock.patch.dict(os.environ, {"HOME": self.home.name})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_mock_install_walks_every_step_and_lists_the_app(self):
        from altpair.jobs import Jobs as JobRunner
        from altpair.web import PageState
        page = PageState(mock=True)
        jobs = JobRunner(page, signin=None, mock=True)
        self.assertTrue(jobs.install_app("sidestore"))
        self.assertFalse(jobs.install_app("altstore"), "one job at a time")
        stages = set()
        for _ in range(200):
            job = page.snapshot()["job"]
            stages.add(job["stage"])
            if job["done"]:
                break
            time.sleep(0.05)
        self.assertTrue(job["ok"], job)
        self.assertTrue({"download", "sign", "install", "handover"} <= stages)
        self.assertEqual([a["name"] for a in page.snapshot()["apps"]], ["SideStore"])
        page.dismiss_job()
        self.assertIsNone(page.snapshot()["job"])

    def test_cancel_stops_a_job(self):
        from altpair.jobs import Jobs as JobRunner
        from altpair.web import PageState
        page = PageState(mock=True)
        jobs = JobRunner(page, signin=None, mock=True)
        jobs.install_app("altload")
        time.sleep(0.3)
        jobs.cancel()
        for _ in range(100):
            if page.snapshot()["job"]["done"]:
                break
            time.sleep(0.05)
        self.assertFalse(page.snapshot()["job"]["ok"])

    def test_an_unknown_app_or_link_is_refused(self):
        from altpair.jobs import JobError, Jobs as JobRunner
        from altpair.web import PageState
        jobs = JobRunner(PageState(), signin=None)
        with self.assertRaises(JobError):
            jobs.install_app("nope")
        with self.assertRaises(JobError):
            jobs.install_url("http://insecure.example/a.ipa")


if __name__ == "__main__":
    unittest.main()
