# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Background check of the loopback VPN (LocalDevVPN or WireGuard).

One thread sends to 10.7.0.1 and looks for the answer. That covers both
apps, and the traffic starts the WireGuard handshake. A slow handshake is
retried inside one check, and a connection already seen is only given up
after several failed checks in a row."""

import threading

from .log import line as log

CHECKING, CONNECTED, OFF, OTHER = "checking", "connected", "off", "other"
INTERVAL = 4.0
TRIES = 3
WAIT = 2
LOST_AFTER = 3


def _probe(wait):
    from .device import session
    return session.looped(wait)


def _discover():
    from .pairing import netinfo
    return netinfo.discover()


class VpnMonitor:
    def __init__(self, publish, busy=lambda: False, probe=_probe, discover=_discover, interval=INTERVAL):
        self.publish = publish
        self.busy = busy
        self.probe = probe
        self.discover = discover
        self.interval = interval
        self.status = CHECKING
        self.failures = 0
        self.stop_flag = threading.Event()
        self.wake = threading.Event()
        self.thread = None

    def start(self):
        if self.thread is None:
            self.thread = threading.Thread(target=self._loop, name="altpair-vpn", daemon=True)
            self.thread.start()
        return self

    def poke(self):
        self.wake.set()

    def stop(self):
        self.stop_flag.set()
        self.wake.set()
        if self.thread is not None and self.thread is not threading.current_thread():
            self.thread.join(5)

    def _loop(self):
        while not self.stop_flag.is_set():
            if not self.busy():
                try:
                    self.check()
                except Exception as e:
                    log("vpn: %s" % e)
            self.wake.wait(self.interval)
            self.wake.clear()

    def check(self):
        """One check, retried; the status it leads to."""
        up = False
        for n in range(TRIES):
            if self.stop_flag.is_set() or self.busy():
                return self.status
            try:
                up = bool(self.probe(WAIT))
            except OSError:
                up = False
            if up:
                break
        if up:
            self.failures = 0
            return self._set(CONNECTED)
        self.failures += 1
        if self.status == CONNECTED and self.failures < LOST_AFTER:
            return self.status
        try:
            found = self.discover().get("vpn")
        except Exception:
            found = None
        return self._set(OTHER if found and not found.get("loopback") else OFF)

    def _set(self, status):
        if status != self.status:
            log("vpn: %s" % status)
            self.status = status
        self.publish(status)
        return status
