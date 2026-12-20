# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Verified download and safe extraction for install.sh and `altpair update`."""

import hashlib
import os
import re
import shutil
import tempfile
import urllib.error
import urllib.request
import zipfile

MAX_ARCHIVE = 100 * 1024 * 1024
MAX_EXTRACTED = 200 * 1024 * 1024
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}(?:\s+.*)?$")


class InstallError(Exception):
    """A download or package could not be verified and installed."""


def parse_sha256(text):
    line = text.strip().splitlines()
    if not line or not SHA256_RE.fullmatch(line[0].strip()):
        raise InstallError("The published SHA-256 file is invalid.")
    return line[0][:64].lower()


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_archive(path, published):
    expected = parse_sha256(published)
    actual = sha256_file(path)
    if actual != expected:
        raise InstallError("The downloaded package did not match its SHA-256.")
    if not zipfile.is_zipfile(path):
        raise InstallError("The verified download is not a ZIP package.")


def _safe_members(archive):
    total = 0
    names = []
    for member in archive.infolist():
        name = member.filename
        parts = name.replace("\\", "/").split("/")
        if name.startswith(("/", "\\")) or any(part in ("", ".", "..") for part in parts[:-1]):
            raise InstallError("The package contains an unsafe path.")
        if any(":" in part for part in parts):
            raise InstallError("The package contains an unsafe path.")
        total += member.file_size
        if total > MAX_EXTRACTED:
            raise InstallError("The package is larger than the allowed extraction size.")
        names.append(member)
    return names


def extract_verified(path, destination):
    """Verify every archive path before extracting any package files."""
    if os.path.getsize(path) > MAX_ARCHIVE:
        raise InstallError("The package is larger than the allowed download size.")
    with zipfile.ZipFile(path) as archive:
        members = _safe_members(archive)
        os.makedirs(destination, exist_ok=True)
        root = os.path.realpath(destination)
        for member in members:
            target = os.path.realpath(os.path.join(root, member.filename))
            if target != root and not target.startswith(root + os.sep):
                raise InstallError("The package contains an unsafe path.")
        archive.extractall(root, members)


def fetch_expected_hash(url, timeout=30):
    """Read the fixed release hash from the published install script."""
    if not url.lower().startswith("https://"):
        raise InstallError("The published install script must use HTTPS.")
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            text = response.read(64 * 1024 + 1).decode("utf-8")
    except (OSError, UnicodeError, urllib.error.URLError) as error:
        raise InstallError("Could not read the published install script: " + str(error)) from error
    if len(text) > 64 * 1024:
        raise InstallError("The published install script is too large.")
    match = re.search(r"(?m)^EXPECTED_SHA256=([0-9a-f]{64})$", text)
    if not match:
        raise InstallError("The published install script has no valid package SHA-256.")
    package = re.search(r"(?m)^PACKAGE_URL=(https://github\.com/mirazbakis/AltPair/releases/[^\s\"']+\.zip)$", text)
    if package:
        return match.group(1), package.group(1)
    return match.group(1), None


def fetch_verified(urls, destination, expected, timeout=30):
    """Fetch from each HTTPS host and verify against a separately obtained hash."""
    expected = expected.strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise InstallError("The expected package SHA-256 is invalid.")
    failures = []
    os.makedirs(os.path.dirname(os.path.abspath(destination)), exist_ok=True)
    for base in urls:
        if not base.lower().startswith("https://"):
            raise InstallError("Package hosts must use HTTPS.")
        archive_path = None
        try:
            with urllib.request.urlopen(base, timeout=timeout) as response:
                data = response.read(MAX_ARCHIVE + 1)
            if len(data) > MAX_ARCHIVE:
                raise InstallError("The package is larger than the allowed download size.")
            fd, archive_path = tempfile.mkstemp(prefix=".altpair-", suffix=".zip",
                                                dir=os.path.dirname(os.path.abspath(destination)))
            with os.fdopen(fd, "wb") as target:
                target.write(data)
            verify_archive(archive_path, expected)
            os.replace(archive_path, destination)
            return destination
        except (OSError, UnicodeError, urllib.error.URLError, zipfile.BadZipFile, InstallError) as error:
            failures.append(str(error))
        finally:
            if archive_path and os.path.exists(archive_path):
                os.remove(archive_path)
    raise InstallError("Could not fetch a verified package: " + "; ".join(failures))


def install_extracted(extracted, app_root):
    """Replace the package and its notices, rolling back if any move fails."""
    extracted = os.path.abspath(extracted)
    app_root = os.path.abspath(app_root)
    module = os.path.join(extracted, "altpair")
    if not os.path.isfile(os.path.join(module, "__init__.py")):
        raise InstallError("The package has no altpair module.")
    legal = {
        "LICENSE": os.path.join(module, "LICENSE"),
        "THIRD_PARTY_NOTICES.md": os.path.join(module, "THIRD_PARTY_NOTICES.md"),
    }
    if not all(os.path.isfile(path) for path in legal.values()):
        raise InstallError("The package is missing its licence or third-party notices.")
    launcher = os.path.join(extracted, "launcher")
    if not os.path.isfile(launcher):
        raise InstallError("The package is missing its launcher.")

    os.makedirs(app_root, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".altpair-transaction-", dir=app_root) as transaction:
        candidate = os.path.join(transaction, "candidate")
        previous = os.path.join(transaction, "previous")
        os.mkdir(candidate)
        os.mkdir(previous)
        shutil.copytree(module, os.path.join(candidate, "altpair"))
        for name, source in legal.items():
            shutil.copy2(source, os.path.join(candidate, name))
        shutil.copy2(launcher, os.path.join(candidate, "launcher"))

        backed_up = []
        installed = []
        try:
            names = ("altpair", "LICENSE", "THIRD_PARTY_NOTICES.md", "launcher")
            for name in names:
                target = os.path.join(app_root, name)
                old = os.path.join(previous, name)
                if os.path.lexists(target):
                    os.replace(target, old)
                    backed_up.append(name)
                os.replace(os.path.join(candidate, name), target)
                installed.append(name)
        except OSError as error:
            rollback_errors = []
            for name in reversed(installed):
                try:
                    _remove_path(os.path.join(app_root, name))
                except OSError as rollback_error:
                    rollback_errors.append(str(rollback_error))
            for name in reversed(backed_up):
                try:
                    os.replace(os.path.join(previous, name), os.path.join(app_root, name))
                except OSError as rollback_error:
                    rollback_errors.append(str(rollback_error))
            if rollback_errors:
                raise InstallError("Package replacement failed and rollback was incomplete: " +
                                   "; ".join(rollback_errors)) from error
            raise InstallError("Could not replace the installed package: " + str(error)) from error


def _remove_path(path):
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)
    elif os.path.lexists(path):
        os.remove(path)


def install_update(urls, published_script_url, archive_path, app_root, timeout=30):
    """Download, verify, extract, and atomically replace an installed release."""
    archive_path = os.path.abspath(archive_path)
    app_root = os.path.abspath(app_root)
    os.makedirs(os.path.dirname(archive_path), exist_ok=True)
    os.makedirs(app_root, exist_ok=True)
    try:
        expected, package = fetch_expected_hash(published_script_url, timeout=timeout)
        fetch_verified((package,) + tuple(urls) if package else urls, archive_path, expected, timeout=timeout)
        with tempfile.TemporaryDirectory(prefix=".altpair-extract-", dir=app_root) as extracted:
            extract_verified(archive_path, extracted)
            install_extracted(extracted, app_root)
        with open(os.path.join(os.path.dirname(app_root), "installed.sha256"), "w", encoding="ascii") as noted:
            noted.write(expected)
    finally:
        try:
            os.remove(archive_path)
        except FileNotFoundError:
            pass
