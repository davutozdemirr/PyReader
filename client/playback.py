"""FFI boundary for the optional native frame player on Windows x64."""

import ctypes as ct
import threading
from pathlib import Path

from language import tr

_kernel = None
if hasattr(ct, "WinDLL"):
    _kernel = ct.WinDLL("kernel32")
    _kernel.GetCurrentThread.restype = ct.c_void_p
    _kernel.GetThreadPriority.argtypes = [ct.c_void_p]
    _kernel.SetThreadPriority.argtypes = [ct.c_void_p, ct.c_int]


def interactive_priority():
    """One step up for UI work only. Child processes inherit normal process priority."""
    if _kernel is not None:
        thread = _kernel.GetCurrentThread()
        if _kernel.GetThreadPriority(thread) == 0 and _kernel.SetThreadPriority(thread, 1):
            return 0
    return None


def restore_priority(previous):
    if previous is not None:
        _kernel.SetThreadPriority(_kernel.GetCurrentThread(), previous)


class Frame(ct.Structure):
    _fields_ = [("offset", ct.c_uint64), ("length", ct.c_uint32), ("crc", ct.c_uint32)]


class Target(ct.Structure):
    _fields_ = [("hwnd", ct.c_void_p), ("width", ct.c_int), ("height", ct.c_int)]


class Sample(ct.Structure):
    _fields_ = [("tick", ct.c_int64), ("number", ct.c_uint32), ("mask", ct.c_uint32)]


class Playback:
    """Own native state until the last presentation returns, including during shutdown."""

    def __init__(self, archive, index):
        self.library = ct.WinDLL(str(Path(__file__).with_name("pyreader_frames.dll")))
        lib = self.library
        ptr = ct.c_void_p
        lib.open_player.argtypes = []
        lib.open_player.restype = ptr
        lib.play.argtypes = [ptr, ct.c_wchar_p, ct.POINTER(Frame)]
        lib.play.restype = ct.c_int
        lib.set_targets.argtypes = [ptr, ct.POINTER(Target), ct.c_int]
        lib.samples.argtypes = [ptr, ct.POINTER(Sample), ct.POINTER(ct.c_int64)]
        lib.samples.restype = ct.c_uint
        lib.request_stop.argtypes = [ptr]
        lib.free_player.argtypes = [ptr]
        for fn in (lib.set_targets, lib.request_stop, lib.free_player):
            fn.restype = None
        self.frames = (Frame * 1530)(
            *(Frame(*index[f"{s}/{i}"]) for s in range(5) for i in range(90 if s == 4 else 360))
        )
        self.archive = str(archive)
        self.lock = threading.Lock()
        self.ctx = lib.open_player()
        if not self.ctx:
            raise OSError(tr("Unable to allocate frame buffers.", "Çizim belleği ayrılamadı."))

    def update(self, targets, greet=False):
        slots = (Target * 4)()
        for slot, hwnd, (w, h) in targets:
            if 0 <= slot < 4 and w > 0 and h > 0:
                slots[slot] = Target(hwnd, w, h)
        with self.lock:
            if self.ctx:
                self.library.set_targets(self.ctx, slots, greet)

    def run(self):
        try:
            return self.library.play(self.ctx, self.archive, self.frames)
        finally:
            with self.lock:
                self.library.free_player(self.ctx)
                self.ctx = None

    def stop(self):
        with self.lock:
            if self.ctx:
                self.library.request_stop(self.ctx)

    def presentations(self):
        """Return recent successful blits and their monotonic timestamps."""
        ring = (Sample * 8192)()
        hz = ct.c_int64()
        with self.lock:
            if not self.ctx:
                return []
            size = self.library.samples(self.ctx, ring, ct.byref(hz))
        return [(e.tick / hz.value, e.number, e.mask) for e in ring[:size]]
