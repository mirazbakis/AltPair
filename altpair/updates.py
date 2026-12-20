# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Looks whether the published altpair is newer than this one, or is this
version built again. The published install script names both the version and
the package's SHA-256; installing notes the SHA-256 it installed."""

import re

from . import __version__, install, state

INSTALLED = "installed.sha256"
HOW = " Close altpair and run: altpair update"


def _numbers(version):
    return tuple(int(n) for n in re.findall(r"\d+", version.split("-")[0]))


def message(url, published, installed, current=__version__):
    """What to tell, or "" when this altpair is the published one."""
    found = re.search(r"/download/v([0-9][0-9A-Za-z.\-]*)/", url or "")
    if found and _numbers(found.group(1)) > _numbers(current):
        return "altpair %s is available. You have %s.%s" % (found.group(1), current, HOW)
    if found and _numbers(found.group(1)) < _numbers(current):
        return ""
    if installed and installed != published:
        return "This release was updated since your last install." + HOW
    return ""


def look(script_url):
    published, url = install.fetch_expected_hash(script_url, timeout=15)
    return message(url, published, state.read_text(INSTALLED).strip())
