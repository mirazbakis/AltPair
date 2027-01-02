# altpair. Copyright (C) 2027 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Settings › Anisette: which server signs in, which ones answer, and starting
the sign-in data again."""

import glob
import os
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from . import accounts, http, state
from .apple import anisette

AUTOMATIC = "auto"
# The names AltLoad shows for them.
NAMES = {
    "https://new.ani.sidestore.io": "SideStore (New)",
    "https://ani3.stikstore.app": "StikStore",
    "https://mac-ani.jkcoxson.com": "jkcoxson (Mac ADI)",
    "https://ani.jkcoxson.com": "jkcoxson (Windows ADI)",
    "https://ani2.stikstore.app": "StikStore 2",
    "https://ani.sidestore.io": "SideStore",
    "https://ani.iloader.app": "iloader",
}


def named(address):
    return {"name": NAMES.get(address) or urlsplit(address).hostname or address, "address": address}


def servers():
    """The list to pick from; any other address is Custom."""
    return [named(a) for a in anisette.SERVERS]


def chosen():
    return anisette.chosen() or AUTOMATIC


def choose(server):
    server = str(server or "").strip().rstrip("/")
    if server == AUTOMATIC:
        state.update_settings({"anisette": ""})
        return
    parts = urlsplit(server)
    if parts.scheme not in ("https", "http") or not parts.hostname or parts.username or parts.query \
            or parts.fragment or any(c <= " " for c in server):
        raise ValueError("An anisette server's link starts with https://.")
    changes = {"anisette": server}
    if server not in anisette.SERVERS:
        changes["anisette_servers"] = ([u for u in anisette.added() if u != server] + [server])[-8:]
    state.update_settings(changes)


def _timed(address):
    client = http.Client(timeout=5, fresh=True)
    start = time.monotonic()
    try:
        r = client.get(address + "/v3/client_info", timeout=5)
        if not r.ok or not isinstance(r.json().get("client_info"), str):
            return None
    except (http.HttpError, AttributeError, ValueError):
        return None
    return int((time.monotonic() - start) * 1000)


def status():
    """Every server with how long it takes to answer (None: it doesn't), fastest first."""
    from .apple import gsa
    listed = anisette.SERVERS + [u for u in anisette.added() if u not in anisette.SERVERS]
    try:
        live = http.Client(timeout=10, fresh=True).get(gsa.SERVER_LIST, timeout=10).json().get("servers") or []
    except (http.HttpError, AttributeError, ValueError):
        live = []
    for s in live:
        if isinstance(s, dict) and s.get("kind") in (1, 2) and isinstance(s.get("address"), str):
            a = s["address"].rstrip("/")
            if a.startswith("https://") and a not in listed:
                listed.append(a)
    with ThreadPoolExecutor(8) as pool:
        times = list(pool.map(_timed, listed))
    out = [dict(named(a), ms=ms) for a, ms in zip(listed, times)]
    out.sort(key=lambda s: (s["ms"] is None, s["ms"] or 0))
    return out


def from_server():
    """What the first server that answers calls itself, for Client Config."""
    c = anisette.chosen()
    for server in ([c] if c else []) + anisette.SERVERS:
        try:
            info = anisette.advertised(http.Client(timeout=8, fresh=True), server)
        except RuntimeError:
            continue
        return {"host": urlsplit(server).hostname, "clientInfo": info["client_info"].strip(),
                "userAgent": info["user_agent"].strip() or anisette.AKD_USER_AGENT}
    raise RuntimeError("No anisette server answered.")


def reset():
    """Removes the anisette identities, and the sessions that belong to them. The
    signing keys stay."""
    for email in accounts.emails():
        accounts.forget(email)
    for folder in [state.home()] + glob.glob(os.path.join(state.home(), "accounts", "*")):
        for name in glob.glob(os.path.join(folder, "anisette-*")):
            os.remove(name)
