# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Build the release ZIP and update the install script's pinned hash."""

import argparse
import hashlib
import os
from pathlib import Path
import re
import stat
import zipfile


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "altpair"
INSTALLER = ROOT / "install.sh"

LAUNCHER = """#!/usr/bin/env python3
import os
import runpy
import sys

sys.path.insert(0, os.path.join(os.path.expanduser("~"), "Documents", ".altpair", "app"))
sys.argv[0] = "altpair"
runpy.run_module("altpair", run_name="__main__")
"""


def build(destination):
    destination = Path(destination).resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not (PACKAGE / "__init__.py").is_file():
        raise ValueError("altpair package is missing __init__.py")
    if not (ROOT / "LICENSE").is_file() or not (ROOT / "THIRD_PARTY_NOTICES.md").is_file():
        raise ValueError("LICENSE and THIRD_PARTY_NOTICES.md are required")

    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(PACKAGE.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            relative = path.relative_to(ROOT).as_posix()
            archive.write(path, relative)
        archive.writestr("altpair/LICENSE", (ROOT / "LICENSE").read_bytes())
        archive.writestr("altpair/THIRD_PARTY_NOTICES.md", (ROOT / "THIRD_PARTY_NOTICES.md").read_bytes())
        info = zipfile.ZipInfo("launcher")
        info.external_attr = (stat.S_IFREG | 0o755) << 16
        archive.writestr(info, LAUNCHER.encode("utf-8"))

    digest = hashlib.sha256(destination.read_bytes()).hexdigest()
    script = INSTALLER.read_text(encoding="utf-8")
    updated, count = re.subn(
        r"(?m)^EXPECTED_SHA256=[0-9a-f]{64}$",
        "EXPECTED_SHA256=" + digest,
        script,
    )
    if count != 1:
        raise ValueError("install.sh must contain exactly one EXPECTED_SHA256 line")
    INSTALLER.write_text(updated, encoding="utf-8")
    return digest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", nargs="?", default=str(ROOT / "dist" / "altpair.zip"))
    args = parser.parse_args(argv)
    try:
        print(build(args.destination))
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
