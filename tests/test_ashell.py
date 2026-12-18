# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Standard-library tests for the a-Shell tunnel and verified installer."""

import hashlib
import io
import os
import socket
import tempfile
import threading
import unittest
import zipfile
from unittest.mock import patch
from urllib.error import URLError

from altpair import install, tunnel


class FakeResponse:
    def __init__(self, value):
        self.value = value

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, size=-1):
        return self.value if size < 0 else self.value[:size]


class Tunnel(unittest.TestCase):
    def test_known_answers_and_handshake(self):
        self.assertEqual(tunnel.self_test(), [])
        self.assertEqual(tunnel.handshake_self_test(), "")

    def test_both_published_server_key_sets(self):
        current = tunnel.Responder(port=tunnel.PORT)
        older = tunnel.Responder(port=tunnel.OLDER_PORT)
        self.assertEqual(current.private, tunnel.b64(tunnel.SERVER_PRIVATE))
        self.assertEqual(current.peer_public, tunnel.b64(tunnel.CLIENT_PUBLIC))
        self.assertEqual(older.private, tunnel.b64(tunnel.OLDER_SERVER_PRIVATE))
        self.assertEqual(older.peer_public, tunnel.b64(tunnel.OLDER_CLIENT_PUBLIC))

    def test_reflection_swaps_ipv4_addresses_and_drops_padding(self):
        packet = bytes([0x45, 0, 0, 20, 0, 0, 0, 0, 64, 6, 0, 0,
                        10, 7, 1, 1, 10, 7, 0, 1]) + b"\0\0\0"
        reflected = tunnel.reflect(packet)
        self.assertEqual(len(reflected), 20)
        self.assertEqual(reflected[12:20], bytes([10, 7, 0, 1, 10, 7, 1, 1]))
        self.assertIsNone(tunnel.reflect(b"\x60" + b"\0" * 39))

    def test_responder_answers_wireguard_udp(self):
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()
        stop = threading.Event()
        state = {}
        worker = threading.Thread(
            target=tunnel.serve_port,
            args=(port, stop, lambda p, value: state.update({p: value})),
            daemon=True,
        )
        worker.start()
        self.addCleanup(stop.set)
        deadline = threading.Event()
        for _ in range(50):
            if state.get(port) == "listening":
                break
            deadline.wait(0.02)
        self.assertEqual(state.get(port), "listening")

        app = tunnel.Responder(
            "AIIeeUDvk3NeAFJ9BWCQvPJize/9WZibMnGJ/0rt5k4=",
            "kHDoekeYhBvfW9a9UQ+UCmpbG423eejTjcjW+DT+JF0=",
        )
        client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        client.settimeout(2)
        self.addCleanup(client.close)
        client.sendto(b"\x04" + b"\0" * 47, ("127.0.0.1", port))
        self.assertEqual(len(client.recvfrom(200)[0]), 148)
        self.assertEqual(state.get(port), "connecting")

        client.sendto(app.initiate(), ("127.0.0.1", port))
        response = client.recvfrom(200)[0]
        self.assertEqual(len(response), 92)
        self.assertEqual(state.get(port), "connected")
        self.assertEqual(len(app.handle(response)), 32)
        worker.join(timeout=1)


class VerifiedInstaller(unittest.TestCase):
    def test_checksum_format_and_content(self):
        self.assertEqual(install.parse_sha256("A" * 64 + "  altpair.zip\n"), "a" * 64)
        with self.assertRaises(install.InstallError):
            install.parse_sha256("not a checksum")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "package.zip")
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("altpair/__init__.py", "__version__ = 'test'\n")
            with open(path, "rb") as source:
                digest = hashlib.sha256(source.read()).hexdigest()
            install.verify_archive(path, digest + "  package.zip")
            with self.assertRaises(install.InstallError):
                install.verify_archive(path, "0" * 64)

    def test_extraction_rejects_traversal_before_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "unsafe.zip")
            destination = os.path.join(tmp, "out")
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("../escape", "bad")
            with self.assertRaises(install.InstallError):
                install.extract_verified(path, destination)
            self.assertFalse(os.path.exists(os.path.join(tmp, "escape")))

    def test_verified_package_extracts(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "package.zip")
            destination = os.path.join(tmp, "out")
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("altpair/entry.py", "ready = True\n")
            install.extract_verified(path, destination)
            with open(os.path.join(destination, "altpair", "entry.py"), encoding="utf-8") as source:
                self.assertEqual(source.read(), "ready = True\n")

    def test_update_replaces_module_and_legal_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            extracted = os.path.join(tmp, "extracted")
            app_root = os.path.join(tmp, "installed")
            os.makedirs(os.path.join(extracted, "altpair"))
            os.makedirs(os.path.join(app_root, "altpair"))
            with open(os.path.join(extracted, "altpair", "__init__.py"), "w") as target:
                target.write("__version__ = '2'\n")
            with open(os.path.join(extracted, "altpair", "LICENSE"), "w") as target:
                target.write("new license\n")
            with open(os.path.join(extracted, "altpair", "THIRD_PARTY_NOTICES.md"), "w") as target:
                target.write("new notices\n")
            with open(os.path.join(extracted, "launcher"), "w") as target:
                target.write("#!/bin/sh\n")
            with open(os.path.join(app_root, "altpair", "__init__.py"), "w") as target:
                target.write("__version__ = '1'\n")

            install.install_extracted(extracted, app_root)

            with open(os.path.join(app_root, "altpair", "__init__.py")) as source:
                self.assertEqual(source.read(), "__version__ = '2'\n")
            with open(os.path.join(app_root, "LICENSE")) as source:
                self.assertEqual(source.read(), "new license\n")
            with open(os.path.join(app_root, "THIRD_PARTY_NOTICES.md")) as source:
                self.assertEqual(source.read(), "new notices\n")

    def test_update_requires_legal_files_before_replacing(self):
        with tempfile.TemporaryDirectory() as tmp:
            extracted = os.path.join(tmp, "extracted")
            app_root = os.path.join(tmp, "installed")
            os.makedirs(os.path.join(extracted, "altpair"))
            os.makedirs(os.path.join(app_root, "altpair"))
            with open(os.path.join(extracted, "altpair", "__init__.py"), "w") as target:
                target.write("__version__ = '2'\n")
            with open(os.path.join(app_root, "altpair", "__init__.py"), "w") as target:
                target.write("__version__ = '1'\n")

            with self.assertRaises(install.InstallError):
                install.install_extracted(extracted, app_root)

            with open(os.path.join(app_root, "altpair", "__init__.py")) as source:
                self.assertEqual(source.read(), "__version__ = '1'\n")

    def test_fetch_expected_hash_reads_only_pinned_install_script(self):
        expected = "a" * 64
        with patch("altpair.install.urllib.request.urlopen", return_value=FakeResponse(
            ("EXPECTED_SHA256=%s\n" % expected).encode()
        )):
            self.assertEqual(install.fetch_expected_hash("https://example.invalid/install.sh"), (expected, None))
        with self.assertRaises(install.InstallError):
            install.fetch_expected_hash("http://example.invalid/install.sh")

    def test_fetch_verifies_expected_hash_and_tries_fallback(self):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr("altpair/__init__.py", "__version__ = '2'\n")
        payload = stream.getvalue()
        expected = hashlib.sha256(payload).hexdigest()

        def first_fails(url, timeout):
            if url.endswith("/primary.zip"):
                raise URLError("unavailable")
            return FakeResponse(payload)

        with tempfile.TemporaryDirectory() as tmp:
            destination = os.path.join(tmp, "altpair.zip")
            with patch("altpair.install.urllib.request.urlopen", side_effect=first_fails):
                self.assertEqual(
                    install.fetch_verified(
                        ("https://example.invalid/primary.zip", "https://backup.invalid/altpair.zip"),
                        destination, expected,
                    ),
                    destination,
                )
            with open(destination, "rb") as source:
                self.assertEqual(source.read(), payload)

    def test_fetch_rejects_wrong_hash_on_each_host(self):
        with tempfile.TemporaryDirectory() as tmp:
            destination = os.path.join(tmp, "altpair.zip")
            with patch("altpair.install.urllib.request.urlopen", return_value=FakeResponse(b"not the release")):
                with self.assertRaises(install.InstallError):
                    install.fetch_verified(
                        ("https://example.invalid/primary.zip", "https://backup.invalid/altpair.zip"),
                        destination, "0" * 64,
                    )

    def test_fetch_reports_both_hosts_failing(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("altpair.install.urllib.request.urlopen", side_effect=URLError("offline")):
                with self.assertRaises(install.InstallError):
                    install.fetch_verified(
                        ("https://example.invalid/primary.zip", "https://backup.invalid/altpair.zip"),
                        os.path.join(tmp, "altpair.zip"), "0" * 64,
                    )

    def test_extraction_rejects_absolute_and_parent_paths(self):
        for unsafe in ("../escape", "/absolute", "altpair/../../escape"):
            with self.subTest(path=unsafe), tempfile.TemporaryDirectory() as tmp:
                archive_path = os.path.join(tmp, "unsafe.zip")
                with zipfile.ZipFile(archive_path, "w") as archive:
                    archive.writestr(unsafe, "bad")
                with self.assertRaises(install.InstallError):
                    install.extract_verified(archive_path, os.path.join(tmp, "out"))


if __name__ == "__main__":
    unittest.main()
