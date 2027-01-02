# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
# Copyright (c) 2026 BariStore contributors
# Modified by Miraz Bakis, 2026
"""One pairing run in a-Shell: announce altpair as a pairable host through
the available network paths and wait for Settings to connect. The code is
made when the device starts pairing and shown in altpair's local page. A run
allows six wrong codes; starting a new run creates a fresh host identity."""

import os
import threading
import time

from .. import ashell, state
from ..log import line as log
from . import announcer, identity, ways

DISPLAY_NAME = "AltLoad"
TRIES = 6
WAIT_FOR_DEVICE = 10 * 60
# The first sends happen with a-Shell in front (the tap on Pair), where iOS
# asks for Local Network access; nothing sent by then means it was refused.
LOCAL_NETWORK_WAIT = 20
CANCELLED = "Pairing cancelled."
NO_WIFI = "Pairing needs Wi-Fi. Join a Wi-Fi network and try again."
LOCAL_NETWORK = ("Local Network access is off for %s. Open Settings › Privacy & Security › Local Network, "
                 "turn on %s, then try again.") % (ashell.app_name(), ashell.app_name())
TIMED_OUT = "Pairing timed out. Nothing happened on the iPhone for 10 minutes. Start pairing again."
WRONG_CODE = "The code was wrong six times. Start pairing again."


def record_path():
    return state.path("pairing.plist")


def load_record():
    try:
        with open(record_path(), "rb") as f:
            return identity.PairingRecord.from_bytes(f.read())
    except OSError:
        return None


def adopt_legacy_pairing():
    """Import the existing RemotePairing record used by the retired version."""
    if load_record() is not None:
        return
    old = os.path.join(os.path.expanduser("~"), ".altload", "rp_pairing_file.plist")
    try:
        with open(old, "rb") as f:
            data = f.read()
    except OSError:
        return
    record = identity.PairingRecord.from_bytes(data)
    if record is not None:
        state.write_private(record_path(), record.to_xml())
        log("pair: imported the saved RemotePairing record")


class Failed(Exception):
    """`reason`: no-wifi, local-network, timeout, wrong-code, cancelled or error."""

    def __init__(self, message, reason="error"):
        super().__init__(message)
        self.reason = reason


def run(on_event, cancelled=None, other=None):
    """Pairs; the PairingRecord. `on_event(kind, value)`: ("waiting", None),
    ("code", (code, attempt)), ("wrong", tries_left), ("paired", name).
    `cancelled` (an Event): the page's Cancel, within a second. `other`: pairs
    someone else's iPhone (its address, or "") and saves nothing."""
    done = threading.Event()
    seen = {"wrong": 0, "active": time.monotonic()}

    def on_state(st, text):
        seen["active"] = time.monotonic()
        if st == "announcing":
            on_event("waiting", None)
        elif st == "code":
            on_event("code", (text, ann.tries))
        elif st == "wrong":
            seen["wrong"] += 1
            on_event("wrong", TRIES - seen["wrong"])
            if seen["wrong"] >= TRIES:
                done.set()
        elif st in ("paired", "failed", "stopped"):
            done.set()

    ann = announcer.Announcer(state.home(), DISPLAY_NAME, ways.DEFAULT if other is None else ways.OTHER,
                              on_state=on_state, on_log=lambda line: log("pair: %s" % line), other=other)
    if not ann.start():
        raise _why(ann.error)
    try:
        started = time.monotonic()
        while not done.wait(1):
            if cancelled is not None and cancelled.is_set():
                raise Failed(CANCELLED, "cancelled")
            waited = time.monotonic() - started
            if waited > LOCAL_NETWORK_WAIT and ann.state == "announcing" and not any(w.sent for w in ann.ways):
                log("pair: nothing could be sent (%s): no Local Network access" % "; ".join(
                    w.last_error for w in ann.ways if w.last_error))
                raise Failed(LOCAL_NETWORK, "local-network")
            if ann.state in ("announcing", "wrong") and time.monotonic() - seen["active"] > WAIT_FOR_DEVICE:
                raise Failed(TIMED_OUT, "timeout")
        if ann.state == "paired" and ann.record and other is not None:
            ann.record.address = ann.address
            return ann.record
        if ann.state == "paired" and ann.record:
            state.write_private(record_path(), ann.record.to_xml())
            on_event("paired", None)
            return ann.record
        if seen["wrong"] >= TRIES:
            raise Failed(WRONG_CODE, "wrong-code")
        raise _why(ann.error) if ann.error else Failed("Pairing stopped.")
    finally:
        ann.stop()


def _why(error):
    if "Wi-Fi" in error:
        return Failed(NO_WIFI, "no-wifi")
    return Failed(error)
