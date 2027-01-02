# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Redacted, bounded logs for the UI and terminal."""

import collections
import contextlib
import os
import re
import threading
import time

from . import state

_lock = threading.Lock()
_secret_lock = threading.Lock()
_recent = collections.deque(maxlen=400)
_secrets = {}
_EMAIL = re.compile(r"(?i)\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b")
_IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_PATH = re.compile(r"(?<![\w:])(?:/[^ \n\t]+)+")
_CODE = re.compile(r"(?<!\d)\d{6}(?!\d)")


def redact(text):
    text = str(text)
    with _secret_lock:
        secrets = tuple(_secrets)
    for secret in sorted(secrets, key=len, reverse=True):
        if secret:
            text = text.replace(secret, "[secret]")
    text = _EMAIL.sub("[email]", text)
    text = _IPV4.sub("[address]", text)
    text = _PATH.sub("[path]", text)
    return _CODE.sub("[code]", text)


@contextlib.contextmanager
def secret_context(secret):
    value = str(secret)
    if value:
        with _secret_lock:
            _secrets[value] = _secrets.get(value, 0) + 1
    try:
        yield
    finally:
        if value:
            with _secret_lock:
                count = _secrets.get(value, 0)
                if count <= 1:
                    _secrets.pop(value, None)
                else:
                    _secrets[value] = count - 1


def line(text):
    entry = "%s %s" % (time.strftime("%H:%M:%S", time.gmtime()), redact(text))
    with _lock:
        _recent.append(entry)
        try:
            os.makedirs(state.home(), exist_ok=True)
            with open(state.path("altpair.log"), "a", encoding="utf-8") as stream:
                stream.write(entry + "\n")
        except OSError:
            pass


def clear():
    with _lock:
        _recent.clear()
        try:
            os.remove(state.path("altpair.log"))
        except OSError:
            pass


def recent():
    with _lock:
        return list(_recent)
