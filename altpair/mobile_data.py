# altpair. Copyright (C) 2027 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Installing on mobile data (beta). Without Wi-Fi, iOS refuses new connections
to itself while mobile data is on, takes them in Airplane Mode, and one opened
then goes on working once mobile data is back. The steps are AltLoad's."""

import threading
import time

from .device import lockdown, session as session_mod
from .log import line as log
from .pairing import netinfo

DONE, CANCEL = "I've Done This", "Cancel"
AWAY = "On mobile data, altpair can only connect while you're using it. Join Wi-Fi, or start this in altpair."
TITLE = "Mobile data (beta)"


def needed():
    """Mobile data without Wi-Fi, and no Personal Hotspot to connect over with a
    lockdown record."""
    if session_mod.override_endpoint() or netinfo.wifi_joined() is not False or netinfo.cellular_up() is not True:
        return False
    return lockdown.load() is None or not lockdown.worth_trying(lockdown.local_address())


def _step(jobs, title, message, done):
    """Shows one step until `done()`, or until the user says so."""
    answer = jobs.ask(title, message, [DONE, CANCEL], until=done)
    if answer == CANCEL or jobs.cancelled():
        from .jobs import JobError
        raise JobError("Cancelled.")


def connect(jobs, open_session):
    """The session, opened in Airplane Mode. `open_session(airplane)` connects."""
    from .jobs import JobError
    if not jobs.in_job():
        raise JobError(AWAY)
    log("mobile data: asking for Airplane Mode")
    _step(jobs, "Turn on Airplane Mode",
          "You're on mobile data, where iOS only lets altpair connect in Airplane Mode. Open Control Center, turn "
          "it on, and leave the VPN connected.",
          lambda: netinfo.cellular_up() is False and session_mod.looped(0.6))
    jobs.step("Connecting… Keep Airplane Mode on.")
    session = None
    for attempt in range(1, 4):
        # The listener takes a moment to open.
        time.sleep(1.5)
        try:
            session = open_session(True)
            break
        except Exception as e:
            log("mobile data: try %d failed: %s" % (attempt, e))
            if attempt == 3 or jobs.cancelled():
                raise
    try:
        _step(jobs, "Turn off Airplane Mode",
              "altpair is connected. Turn mobile data back on to go on. Leave the VPN connected.",
              lambda: netinfo.cellular_up() is True)
    except BaseException:
        session.close()
        raise
    return session
