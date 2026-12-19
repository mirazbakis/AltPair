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
"""Use silent audio to keep a-Shell active while altpair opens another app.

The AVFoundation calls are only available on iOS. Elsewhere this helper
cannot keep a process running and reports that through the altpair log.
"""

import ctypes
import threading

from .log import line as log

MIX_WITH_OTHERS = 1             # AVAudioSessionCategoryOptionMixWithOthers
NOTIFY_OTHERS = 1               # AVAudioSessionSetActiveOptionNotifyOthersOnDeactivation
LOOPS = 1                       # AVAudioPlayerNodeBufferLoops
ID = ctypes.c_void_p

_lock = threading.Lock()
_holders = 0
_done = None
_thread = None


class ObjC:
    """objc_msgSend with the types of each call, in an autorelease pool."""

    def __init__(self, *frameworks):
        self.lib = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
        for path in frameworks or ("/System/Library/Frameworks/AVFoundation.framework/AVFoundation",):
            ctypes.CDLL(path)
        self.lib.class_getInstanceMethod.restype = ID
        self.lib.class_getInstanceMethod.argtypes = [ID, ID]
        self.lib.objc_getClass.restype = ID
        self.lib.objc_getClass.argtypes = [ctypes.c_char_p]
        self.lib.sel_registerName.restype = ID
        self.lib.sel_registerName.argtypes = [ctypes.c_char_p]
        self.lib.objc_autoreleasePoolPush.restype = ID
        self.lib.objc_autoreleasePoolPop.argtypes = [ID]
        self.send = ctypes.cast(self.lib.objc_msgSend, ID).value

    def cls(self, name):
        c = self.lib.objc_getClass(name.encode())
        if not c:
            raise OSError("no class %s" % name)
        return c

    def call(self, restype, obj, selector, *args):
        """[obj selector…] with `args` as (ctype, value) pairs."""
        f = ctypes.CFUNCTYPE(restype, ID, ID, *(t for t, _ in args))(self.send)
        return f(obj, self.lib.sel_registerName(selector.encode()), *(v for _, v in args))

    def has(self, cls, selector, meta=False):
        """Whether instances of `cls` (its class methods with `meta`) have a method `selector`."""
        if meta:
            self.lib.object_getClass.restype = ID
            self.lib.object_getClass.argtypes = [ID]
            cls = self.lib.object_getClass(cls)
        return bool(self.lib.class_getInstanceMethod(cls, self.lib.sel_registerName(selector.encode())))

    def new(self, name):
        return self.call(ID, self.call(ID, self.cls(name), "alloc"), "init")

    def string(self, text):
        return self.call(ID, self.cls("NSString"), "stringWithUTF8String:", (ctypes.c_char_p, text.encode()))

    def pool(self):
        return self.lib.objc_autoreleasePoolPush()

    def drain(self, pool):
        self.lib.objc_autoreleasePoolPop(pool)


class Silence:
    """One AVAudioEngine playing silence; the session's category as it was
    before is set again at the end."""

    def __init__(self):
        o = self.o = ObjC()
        self.category = self.engine = self.player = None
        pool = o.pool()
        try:
            self.session = o.call(ID, o.cls("AVAudioSession"), "sharedInstance")
            self.category = o.call(ID, o.call(ID, self.session, "category"), "retain")
            self.options = o.call(ctypes.c_ulong, self.session, "categoryOptions")
            if not o.call(ctypes.c_bool, self.session, "setCategory:withOptions:error:",
                          (ID, o.string("AVAudioSessionCategoryPlayback")), (ctypes.c_ulong, MIX_WITH_OTHERS),
                          (ID, None)):
                raise OSError("the audio session refused its category")
            o.call(ctypes.c_bool, self.session, "setActive:error:", (ctypes.c_bool, True), (ID, None))
            self.engine, self.player = o.new("AVAudioEngine"), o.new("AVAudioPlayerNode")
            o.call(None, self.engine, "attachNode:", (ID, self.player))
            mixer = o.call(ID, self.engine, "mainMixerNode")
            form = o.call(ID, mixer, "outputFormatForBus:", (ctypes.c_ulong, 0))
            frames = int(o.call(ctypes.c_double, form, "sampleRate")) if form else 0
            if not (self.engine and self.player and frames and o.call(ctypes.c_uint32, form, "channelCount")):
                # AVAudioEngine raises an Objective-C exception on what follows without them: a-Shell would end.
                raise OSError("no audio output")
            o.call(None, self.engine, "connect:to:format:", (ID, self.player), (ID, mixer), (ID, form))
            # A new buffer is zeros: silence.
            buffer = o.call(ID, o.call(ID, o.cls("AVAudioPCMBuffer"), "alloc"), "initWithPCMFormat:frameCapacity:",
                            (ID, form), (ctypes.c_uint32, frames))
            if not buffer:
                raise OSError("no audio buffer")
            o.call(None, buffer, "setFrameLength:", (ctypes.c_uint32, frames))
            o.call(None, self.player, "scheduleBuffer:atTime:options:completionHandler:", (ID, buffer), (ID, None),
                   (ctypes.c_ulong, LOOPS), (ID, None))
            o.call(None, buffer, "release")
            self.check()
        except Exception:
            self.close()
            raise
        finally:
            o.drain(pool)

    def check(self):
        """Plays again if it stopped (another app's sound took the session)."""
        o = self.o
        pool = o.pool()
        try:
            if o.call(ctypes.c_bool, self.engine, "isRunning") and o.call(ctypes.c_bool, self.player, "isPlaying"):
                return
            o.call(ctypes.c_bool, self.session, "setActive:error:", (ctypes.c_bool, True), (ID, None))
            if not o.call(ctypes.c_bool, self.engine, "isRunning") and \
                    not o.call(ctypes.c_bool, self.engine, "startAndReturnError:", (ID, None)):
                # A player node told to play while its engine stops raises an exception: not asked.
                raise OSError("the audio engine did not start")
            o.call(None, self.player, "play")
        finally:
            o.drain(pool)

    def close(self):
        """Stops, and sets the session as it was (a message to nil does
        nothing: this also undoes an engine made halfway)."""
        o = self.o
        pool = o.pool()
        try:
            o.call(None, self.player, "stop")
            o.call(None, self.engine, "stop")
            if self.category:
                o.call(ctypes.c_bool, self.session, "setActive:withOptions:error:", (ctypes.c_bool, False),
                       (ctypes.c_ulong, NOTIFY_OTHERS), (ID, None))
                o.call(ctypes.c_bool, self.session, "setCategory:withOptions:error:", (ID, self.category),
                       (ctypes.c_ulong, self.options), (ID, None))
            for x in (self.player, self.engine, self.category):
                o.call(None, x, "release")
        finally:
            o.drain(pool)


def _keep(done):
    try:
        silence = Silence()
    except Exception as e:
        log("awake: no silent audio: %s" % e)
        return
    log("awake: background audio enabled")
    try:
        while not done.wait(2):
            try:
                silence.check()
            except Exception as e:
                log("awake: %s" % e)
    finally:
        silence.close()
        log("awake: silent audio off")


def hold():
    """Keeps a-Shell running until the function returned is called (once);
    holds overlap."""
    global _holders, _done, _thread
    with _lock:
        _holders += 1
        if _holders == 1:
            if _thread is not None:
                _thread.join()
            _done = threading.Event()
            _thread = threading.Thread(target=_keep, args=(_done,), daemon=True, name="awake")
            _thread.start()
    released = []

    def release():
        global _holders
        with _lock:
            if released:
                return
            released.append(True)
            _holders -= 1
            if _holders == 0:
                _done.set()
    return release
