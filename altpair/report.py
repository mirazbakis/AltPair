# altpair. Copyright (C) 2027 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Settings › Report a Problem: the text of a GitHub issue, without what says
who you are. Nothing is sent from here: GitHub opens with it filled in."""

import re
from urllib.parse import urlencode

from . import __version__, ashell, history, log, state
from .device import lockdown
from .pairing import flow

ISSUES = "https://github.com/mirazbakis/AltPair/issues/new?"
LONGEST = 6000      # of a link GitHub still takes
_LINK = re.compile(r"(https?://[^\s?#/]+)[^\s]*")
_ID = re.compile(r"(?i)\b[0-9a-f]{8}-[0-9a-f]{16}\b|\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b|\b[0-9a-f]{24,}\b")
_TEAM = re.compile(r"\b(?=[A-Z0-9]*\d)[A-Z0-9]{10}\b")
_TOKEN = re.compile(r"\b[A-Za-z0-9+/_-]{40,}={0,2}")


def clean(text, names=()):
    text = log.redact(_LINK.sub(r"\1/…", str(text)))
    for name in sorted((n for n in names if n and len(n) > 2), key=len, reverse=True):
        text = re.sub(re.escape(name), "[name]", text, flags=re.I)
    return _TOKEN.sub("[token]", _TEAM.sub("[team]", _ID.sub("[id]", text)))


def _private():
    """Names that could be in the log: the iPhone's and those of its teams."""
    import json
    found = [state.settings().get("device_name")]
    try:
        found += [t.get("name") for t in json.loads(state.read_text("teams.json") or "{}").values() if isinstance(t, dict)]
    except (ValueError, AttributeError):
        pass
    return [n for n in found if isinstance(n, str) and n.lower() not in ("iphone", "ipad")]


def make(said, vpn=""):
    names = _private()
    failed = next((e for e in history.entries() if not e.get("ok")), None)
    pairing = [n for n, there in (("RemotePairing", flow.load_record() is not None),
                                  ("lockdown", lockdown.load() is not None)) if there]
    lines = ["### What happened", "", clean(said.strip(), names) or "(nothing written)", "", "### Details", "",
             "- altpair %s in %s" % (__version__, ashell.app_name()), "- iOS %s" % (ashell.ios_version() or "?"),
             "- VPN: %s" % (vpn or "?"), "- Pairing: %s" % (", ".join(pairing) or "none")]
    if failed:
        lines.append("- Last problem: %s: %s" % (failed.get("kind"), clean(failed.get("text"), names)))
    tail = [clean(x, names) for x in state.read_text("altpair.log").splitlines()[-150:]]
    return "\n".join(lines), "\n".join(tail)


def whole(said, vpn=""):
    head, tail = make(said, vpn)
    return "%s\n\n### Log\n\n```\n%s\n```\n" % (head, tail)


def link(said, vpn=""):
    """A new issue with as much of the log as a link can carry."""
    head, tail = make(said, vpn)
    title = clean(" ".join(said.split()), _private())[:80] or "Problem"
    lines = tail.splitlines()
    while True:
        body = "%s\n\n### Log\n\n```\n%s\n```\n" % (head, "\n".join(lines))
        found = ISSUES + urlencode({"title": title, "body": body})
        if len(found) <= LONGEST or not lines:
            return found[:LONGEST * 2]
        lines = lines[max(1, len(lines) // 6):]
