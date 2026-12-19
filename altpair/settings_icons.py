# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""Apple's own Settings icons, drawn by this iPhone.

Settings' icons are "com.apple.graphic-icon.<name>" types that iOS's
IconServices draws at runtime. This is not public API, so every class and
method is looked up before it is called, and a marker file is left while it
runs: a-Shell would end on a wrong call, and the next start then skips the
icons and the page draws its own."""

import base64
import ctypes
import os
import threading

from . import ashell, state
from .log import line as log

NAMES = (
    "account", "vpn", "paired-devices", "developer-tools", "person-passkey", "app-installation",
    "background-app-refresh", "iphone-on-iphone", "analytics-and-improvements", "repairassistant",
)
PREFIX = "com.apple.graphic-icon."
ICON_SERVICES = "/System/Library/PrivateFrameworks/IconServices.framework/IconServices"
UNIFORM_TYPES = "/System/Library/Frameworks/UniformTypeIdentifiers.framework/UniformTypeIdentifiers"
UIKIT = "/System/Library/Frameworks/UIKit.framework/UIKit"
SIZE, SCALE = 60, 3
ID = ctypes.c_void_p


class CGSize(ctypes.Structure):
    _fields_ = [("width", ctypes.c_double), ("height", ctypes.c_double)]


def marker_path():
    return state.path("icons.marker")


def cache_dir():
    return state.path(os.path.join("icons", ashell.ios_version() or "unknown"))


def draw(name):
    """PNG bytes of iOS's icon `name`, or None when iOS has none or a piece
    of the service is missing. Only ever run on the device."""
    from .awake import ObjC
    o = ObjC(ICON_SERVICES, UNIFORM_TYPES, UIKIT)
    kind = PREFIX + name
    pool = o.pool()
    try:
        ut = o.cls("UTType")
        if not o.has(ut, "typeWithIdentifier:", meta=True):
            return None
        if not o.call(ID, ut, "typeWithIdentifier:", (ID, o.string(kind))):
            return None
        icon_cls, size_cls = o.cls("ISIcon"), o.cls("ISImageDescriptor")
        if not o.has(icon_cls, "prepareImageForDescriptor:"):
            return None
        blank = o.call(ID, icon_cls, "alloc")
        size_blank = o.call(ID, size_cls, "alloc")
        if not blank or not size_blank or not o.call(ctypes.c_bool, blank, "respondsToSelector:",
                                                     (ID, o.lib.sel_registerName(b"initWithType:"))):
            return None
        if not o.call(ctypes.c_bool, size_blank, "respondsToSelector:",
                      (ID, o.lib.sel_registerName(b"initWithSize:scale:"))):
            return None
        icon = o.call(ID, blank, "initWithType:", (ID, o.string(kind)))
        size = o.call(ID, size_blank, "initWithSize:scale:", (CGSize, CGSize(SIZE, SIZE)), (ctypes.c_double, SCALE))
        if not icon or not size:
            return None
        drawn = o.call(ID, icon, "prepareImageForDescriptor:", (ID, size))
        if not drawn or not o.call(ctypes.c_bool, drawn, "respondsToSelector:",
                                   (ID, o.lib.sel_registerName(b"CGImage"))):
            return None
        image = o.call(ID, drawn, "CGImage")
        cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
        cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        cg.CGImageGetTypeID.restype = ctypes.c_ulong
        cf.CFGetTypeID.restype = ctypes.c_ulong
        cf.CFGetTypeID.argtypes = [ID]
        if not image or cf.CFGetTypeID(image) != cg.CGImageGetTypeID():
            return None
        ui = o.call(ID, o.call(ID, o.cls("UIImage"), "alloc"), "initWithCGImage:scale:orientation:",
                    (ID, image), (ctypes.c_double, SCALE), (ctypes.c_long, 0))
        uikit = ctypes.CDLL(UIKIT)
        uikit.UIImagePNGRepresentation.restype = ID
        uikit.UIImagePNGRepresentation.argtypes = [ID]
        data = uikit.UIImagePNGRepresentation(ui) if ui else None
        if not data:
            return None
        length = o.call(ctypes.c_ulong, data, "length")
        pointer = o.call(ID, data, "bytes")
        return ctypes.string_at(pointer, length) if length and pointer else None
    finally:
        o.drain(pool)


class SystemIcons:
    """state: "loading", "ready" (icons holds what iOS drew) or "off"."""

    def __init__(self, names=NAMES, drawer=draw, enabled=None):
        self.names = tuple(names)
        self.drawer = drawer
        self.enabled = ashell.is_ashell() if enabled is None else enabled
        self._lock = threading.Lock()
        self._state = "loading" if self.enabled else "off"
        self._icons = {}
        self.thread = None

    def start(self):
        if not self.enabled:
            return self
        if self.thread is None:
            self.thread = threading.Thread(target=self._load, name="altpair-icons", daemon=True)
            self.thread.start()
        return self

    def snapshot(self):
        with self._lock:
            return {"state": self._state, "icons": dict(self._icons)}

    def _finish(self, status):
        with self._lock:
            self._state = status

    def _load(self):
        if os.path.exists(marker_path()):
            log("icons: the last try did not finish; using the page's own icons")
            return self._finish("off")
        folder = cache_dir()
        found = {}
        for name in self.names:
            try:
                with open(os.path.join(folder, name + ".png"), "rb") as f:
                    data = f.read()
                if data.startswith(b"\x89PNG"):
                    found[name] = data
            except OSError:
                pass
        missing = [n for n in self.names if n not in found]
        if missing:
            try:
                state.write_private(marker_path(), b"drawing")
            except OSError:
                return self._finish("off")
            try:
                for name in missing:
                    try:
                        data = self.drawer(name)
                    except Exception as e:
                        log("icons: %s: %s" % (name, e))
                        data = None
                    if data and data.startswith(b"\x89PNG"):
                        found[name] = data
                        try:
                            state.write_private(os.path.join(folder, name + ".png"), data)
                        except OSError:
                            pass
            finally:
                try:
                    os.remove(marker_path())
                except OSError:
                    pass
        with self._lock:
            self._icons = {n: "data:image/png;base64," + base64.b64encode(d).decode() for n, d in found.items()}
            self._state = "ready" if self._icons else "off"
