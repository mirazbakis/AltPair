# altpair. Copyright (C) 2027 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""What iOS tells about itself: its battery and storage, restarting, Developer
Mode's switch, and its live logs. Requests read from jkcoxson/idevice (MIT):
diagnostics_relay, amfi, os_trace_relay."""

import struct

from . import services

DIAGNOSTICS = ("com.apple.mobile.diagnostics_relay.shim.remote",)
AMFI = ("com.apple.amfi.lockdown.shim.remote",)
TRACE = ("com.apple.os_trace_relay.shim.remote",)
SHOW, TURN_ON = 0, 1
LEVELS = {0: "notice", 1: "info", 2: "debug", 0x10: "error", 0x11: "fault"}


def _ask(session, names, value):
    s = services.ServiceConn.open(session, names)
    try:
        return s.request(value)
    finally:
        s.close()


def battery(d):
    """From iOS's registry. Capacities are in mAh; below 100 they are a percentage."""
    def number(*names):
        return next((d[n] for n in names if isinstance(d.get(n), int) and not isinstance(d[n], bool)), None)
    design, charge = number("DesignCapacity"), number("CurrentCapacity")
    full = next((d[n] for n in ("NominalChargeCapacity", "AppleRawMaxCapacity")
                 if isinstance(d.get(n), int) and d[n] > 100), None)
    heat = number("Temperature")
    return {"charge": charge if charge is not None and 0 <= charge <= 100 else None, "cycles": number("CycleCount"),
            "design": design if design and design > 0 else None, "full": full,
            "health": min(100, full * 100 // design) if design and design > 0 and full else None,
            "temperature": heat / 100 if heat is not None else None, "charging": d.get("IsCharging") is True}


def about(session):
    """Each part is only a detail: one that can't be read is left out."""
    text = lambda k: session.properties.get(k) if isinstance(session.properties.get(k), str) else ""
    out = {"product": text("ProductType"), "version": text("OSVersion"), "build": text("BuildVersion"),
           "battery": None, "storage": None}
    try:
        reply = _ask(session, DIAGNOSTICS, {"Request": "IORegistry", "EntryClass": "IOPMPowerSource"})
        found = (reply.get("Diagnostics") or {}).get("IORegistry")
        out["battery"] = battery(found) if isinstance(found, dict) else None
    except Exception:
        pass
    try:
        afc = services.Afc.open(session)
        try:
            d = afc.device_info()
            out["storage"] = {"total": int(d["FSTotalBytes"]), "free": int(d["FSFreeBytes"])}
        finally:
            afc.close()
    except Exception:
        pass
    return out


def restart(session):
    reply = _ask(session, DIAGNOSTICS, {"Request": "Restart"})
    if reply.get("Status") != "Success":
        raise services.ServiceError("iOS didn't restart (%s)." % reply.get("Status"))


def developer_mode(session, action):
    """SHOW: its switch in iOS Settings. TURN_ON: restarts the iPhone; iOS
    refuses it with a passcode set."""
    reply = _ask(session, AMFI, {"action": action})
    if reply.get("Error"):
        raise services.ServiceError("iOS said: %s" % reply["Error"])
    if "success" not in reply:
        raise services.ServiceError("iOS didn't do that.")


def parse_log(packet):
    """One line of the live logs, or None."""
    try:
        seconds, _, _ = struct.unpack_from("<III", packet, 55)
        level = LEVELS[packet[68]]
        image, message = struct.unpack_from("<HH", packet, 107)
        end = packet.index(b"\0", 129)
    except (struct.error, KeyError, IndexError, ValueError):
        return None
    at = end + 1 + image
    return {"time": seconds, "level": level, "process": packet[129:end].decode("utf-8", "replace").rsplit("/", 1)[-1],
            "text": packet[at:at + max(message - 1, 0)].decode("utf-8", "replace")[:2000]}


def watch(session, stopped, line):
    """Gives `line` each log line until `stopped()`."""
    s = services.ServiceConn.open(session, TRACE)
    try:
        s.send({"Request": "StartActivity", "Pid": -1, "MessageFilter": 65535, "StreamFlags": 60}, True)
        s.conn.read_exact(1)
        if s.recv().get("Status") != "RequestSuccessful":
            raise services.ServiceError("iOS didn't start the logs.")
        while not stopped():
            if s.conn.read_exact(1, 600) != b"\x02":
                raise services.ServiceError("The logs stopped.")
            size = struct.unpack("<I", s.conn.read_exact(4))[0]
            if size > 1 << 24:
                raise services.ServiceError("The logs stopped.")
            found = parse_log(s.conn.read_exact(size))
            if found:
                line(found)
    finally:
        s.close()
