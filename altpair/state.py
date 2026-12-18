# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Private persistent state under ~/Documents/.altpair."""

import json
import os
import threading

_settings_lock = threading.Lock()


def home():
    return os.path.join(os.path.expanduser("~"), "Documents", ".altpair")


def path(name):
    return os.path.join(home(), name)


def write_private(target, data):
    os.makedirs(os.path.dirname(target), exist_ok=True)
    temporary = target + ".tmp"
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data if isinstance(data, (bytes, bytearray)) else data.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    except BaseException:
        try:
            os.remove(temporary)
        except OSError:
            pass
        raise


def read_bytes(name):
    try:
        with open(path(name), "rb") as stream:
            return stream.read()
    except OSError:
        return None


def read_text(name):
    data = read_bytes(name)
    if data is None:
        return ""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return ""


def settings():
    try:
        value = json.loads(read_text("settings.json") or "{}")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def update_settings(changes):
    if not isinstance(changes, dict):
        raise TypeError("settings changes must be a dictionary")
    with _settings_lock:
        current = settings()
        current.update(changes)
        write_private(path("settings.json"), json.dumps(current, sort_keys=True))
    return current
