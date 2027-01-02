# altpair. Copyright (C) 2027 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Settings › Anisette › Client Config: what a sign-in tells Apple about the
device it comes from, set by hand. The names are the ones in SideStore's file.
An empty one is altpair's own value."""

import json

from . import state

# name, header, the other names files have for it, whether Apple takes another value
# for another device.
FIELDS = (
    ("clientInfo", "X-Mme-Client-Info", ("client_info",), True),
    ("userAgent", "User-Agent", ("user_agent",), False),
    ("customDeviceID", "X-Mme-Device-Id", ("custom_device_id", "deviceUniqueIdentifier"), True),
    ("customLocalUserID", "X-Apple-I-MD-LU", ("custom_local_user_id", "localUserID"), True),
    ("customSerialNumber", "X-Apple-I-SRL-NO", ("custom_serial_number", "serialNumber"), True),
    ("customRoutingInfo", "X-Apple-I-MD-RINFO", ("custom_routing_info", "routingInfo"), False),
    ("customLocale", "X-Apple-Locale", ("custom_locale", "locale"), False),
    ("customTimeZone", "X-Apple-I-TimeZone", ("custom_time_zone", "timeZone"), False),
    ("customXcodeVersion", "X-Xcode-Version", ("custom_xcode_version", "xcodeVersion"), False),
)
NAMES = tuple(f[0] for f in FIELDS)
MOST = 400
# The number every sideloader shared, which Apple answers with -20970.
REFUSED_SERIAL = "C02000000000"


class ConfigError(Exception):
    pass


def _clean(values):
    out = {}
    for name, _header, _aliases, _device in FIELDS:
        value = values.get(name)
        value = value.strip() if isinstance(value, str) else ""
        if value and not (name == "customSerialNumber" and value == REFUSED_SERIAL):
            out[name] = value
    return out


def load():
    saved = state.settings().get("client_config")
    return _clean(saved) if isinstance(saved, dict) else {}


def get(name):
    return load().get(name, "")


def _device_of(config):
    return "".join("%s=%s\n" % (name, config[name]) for name, _h, _a, device in FIELDS if device and name in config)


def device():
    """What makes this another device to Apple. An identity, and the token made with
    it, only work as the device they were made as."""
    return _device_of(load())


def identity_part():
    """The same without the client info, which an identity's file name has already."""
    config = load()
    config.pop("clientInfo", None)
    return _device_of(config)


def save(values):
    """Keeps these values. Whether Apple will take it for another device."""
    config = _clean(values)
    for name, header, _aliases, _device in FIELDS:
        value = config.get(name, "")
        if len(value) > MOST or not all(" " <= c <= "~" for c in value):
            raise ConfigError("%s can only have plain letters, digits and signs, on one line." % header)
    before = device()
    state.update_settings({"client_config": config})
    return _device_of(config) != before


def parse(data):
    """The values of a client config file, SideStore's or altpair's."""
    try:
        found = json.loads(data.decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError):
        found = None
    if isinstance(found, dict):
        named = {}
        for name, _header, aliases, _device in FIELDS:
            named[name] = next((found[n] for n in (name,) + aliases if isinstance(found.get(n), str)), "")
        config = {k: v for k, v in _clean(named).items() if len(v) <= MOST}
        if config:
            return config
    raise ConfigError("That file isn't a client config.")


def export_text():
    """The saved values as a file. SideStore only reads one with a client info and a
    user agent."""
    from .apple import anisette
    config = load()
    config.setdefault("clientInfo", anisette.CURRENT_MAC_CLIENT_INFO)
    config.setdefault("userAgent", anisette.CURRENT_MAC_USER_AGENT)
    return json.dumps(config, indent=2, sort_keys=True)


def extra_headers():
    """The values altpair doesn't send unless they are set."""
    config = load()
    return [(header, config[name]) for name, header, _a, _d in FIELDS
            if name in config and name in ("customLocalUserID", "customRoutingInfo", "customLocale",
                                           "customTimeZone")]
