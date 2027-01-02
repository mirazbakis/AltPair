# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Crash reports: the ones iOS keeps, and what they say in plain words."""

import json
import re

from .device import services
from .log import line as log

COPY = ("com.apple.crashreportcopymobile.shim.remote",)
MOVE = ("com.apple.crashreportmover.shim.remote",)
NAME = re.compile(r"^(?P<app>[^/]+)-(?P<date>\d{4}-\d\d-\d\d-\d{6})(\.\d+)?\.ips$")
NOT_APPS = ("JetsamEvent", "Analytics", "stacks", "SiriSearchFeedback")
MOST = 200


def parse_name(name):
    found = NAME.match(name)
    if not found or found["app"].startswith(NOT_APPS):
        return None
    return {"file": name, "app": found["app"], "date": found["date"]}


def listing(session):
    try:
        # Has iOS bring out the reports it still holds back; it says "ping" when done.
        mover = services.ServiceConn.open(session, MOVE)
        try:
            mover.conn.read_exact(4, 8)
        finally:
            mover.close()
    except Exception as e:
        log("crashes: not flushed: %s" % e)
    afc = services.Afc(services.ServiceConn.open(session, COPY))
    try:
        found = [c for c in map(parse_name, afc.read_dir("/")) if c]
    finally:
        afc.close()
    return sorted(found, key=lambda c: c["date"], reverse=True)[:MOST]


def read(session, name):
    if parse_name(name) is None:
        raise ValueError("not a crash report")
    afc = services.Afc(services.ServiceConn.open(session, COPY))
    try:
        return afc.read_file("/" + name, 8 << 20).decode("utf-8", "replace")
    finally:
        afc.close()


def remove(session, names):
    afc = services.Afc(services.ServiceConn.open(session, COPY))
    try:
        for name in names:
            if parse_name(name) is not None:
                afc.remove("/" + name)
    finally:
        afc.close()


def explain(text):
    """{title, advice, error, version} of an .ips: a line about the app, then the crash."""
    head, _, rest = text.partition("\n")
    try:
        head, body = json.loads(head), json.loads(rest)
        if not isinstance(head, dict) or not isinstance(body, dict):
            raise ValueError
    except ValueError:
        return {"title": "altpair can't read this report", "advice": "", "error": "", "version": ""}
    part = lambda key: body.get(key) if isinstance(body.get(key), dict) else {}
    exception, ended = part("exception"), part("termination")
    kind, signal = str(exception.get("type") or ""), str(exception.get("signal") or "")
    title, advice = _cause(kind, signal, ended)
    return {"title": title, "advice": advice, "error": " ".join(x for x in (kind, signal) if x),
            "version": str(head.get("app_version") or "")}


def _cause(kind, signal, ended):
    space = str(ended.get("namespace") or "").upper()
    reasons = ended.get("reasons") if isinstance(ended.get("reasons"), list) else []
    said = "\n".join(map(str, reasons + [ended.get("indicator") or "", ended.get("details") or ""]))
    if space == "CODESIGNING" or space == "DYLD" and re.search("code signature|not valid for use in process", said):
        return "Its signature wasn't accepted", "Install it again. If it needs JIT, open it with Enable JIT."
    if space == "DYLD":
        return "A part of the app is missing", "If you added tweaks or removed extensions, install it again without that."
    if space == "TCC":
        return "It asked for something without saying why", "A tweak can cause this. Install it again without tweaks."
    if space in ("FRONTBOARD", "SPRINGBOARD", "RUNNINGBOARD") and (
            ended.get("code") == 0x8BADF00D or "8badf00d" in said.lower() or "watchdog" in said):
        return "It took too long to answer", "Open it again. If it always happens, try another version."
    if kind == "EXC_RESOURCE":
        return "It used too much", "Close other apps, or install it again with Increased Memory Limit."
    if kind == "EXC_BREAKPOINT" or kind == "EXC_CRASH" and signal == "SIGABRT":
        return "The app stopped itself", "Try it without tweaks, or another version. The report helps its developer."
    if kind == "EXC_BAD_ACCESS":
        return "A bug in the app", "Try another version, or install it without tweaks."
    return "iOS doesn't say why", "The report has the details for the app's developer."
