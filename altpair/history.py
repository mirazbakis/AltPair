# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""What altpair did lately, and how it went."""

import json
import threading
import time

from . import state

MOST = 60
_lock = threading.Lock()


def entries():
    try:
        found = json.loads(state.read_text("history.json") or "[]")
    except ValueError:
        return []
    return [e for e in found if isinstance(e, dict)] if isinstance(found, list) else []


def add(kind, name, ok, text, again=None):
    """`again`: what installs it once more: [key], or [source, bundle ID]."""
    with _lock:
        kept = [{"kind": kind, "name": str(name)[:80], "ok": bool(ok), "text": str(text)[:400],
                 "at": int(time.time()), "again": list(again or ())}] + entries()
        state.write_private(state.path("history.json"), json.dumps(kept[:MOST]))


def clear():
    with _lock:
        state.write_private(state.path("history.json"), "[]")
