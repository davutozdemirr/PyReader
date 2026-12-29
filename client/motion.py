"""Time-based playback of pre-rendered 3D scenes.

The Windows drawing thread owns no Tk objects. Only the Tk event loop may
configure widgets. Frames are read on demand, never queued or pre-expanded.
"""

import ctypes
import os
import struct
import threading
import time
import tkinter as tk
from ctypes import wintypes
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile
from zlib import crc32

import lz4.block
from language import tr
from PIL import Image, ImageTk
from playback import Playback

FPS = 60
STEPS = 6 * FPS
WAVE = 90
BACKGROUND = "#111a29"
SIZES = ((360, 272), (110, 110), (110, 110), (110, 110), (360, 272))


class FramePack:
    """Only retain offsets for our flat, stored archive. Each reader owns its file position."""

    def __init__(self, path, index=None):
        if index is None:
            index = {}
            with ZipFile(path) as archive:
                for item in archive.infolist():
                    if (
                        item.compress_type != ZIP_STORED
                        or item.flag_bits
                        or item.extra
                        or item.file_size > 512 * 1024
                    ):
                        raise ValueError(tr("Unexpected model format", "Beklenmeyen model biçimi"))
                    # The renderer writes a 30-byte local header and a numeric ASCII name.
                    offset = item.header_offset + 30 + len(item.filename.encode("ascii"))
                    index[item.filename] = (offset, item.file_size, item.CRC)
        self.index = index
        self.file = open(path, "rb")

    def read(self, name):
        offset, count, checksum = self.index[name]
        if self.file.tell() != offset:
            self.file.seek(offset)
        block = self.file.read(count)
        if len(block) != count or crc32(block) != checksum:
            raise ValueError(tr("Invalid frame data", "Model karesi bozuk"))
        return block

    def close(self):
        self.file.close()


def pixels(pack, model, number):
    width, height = SIZES[model]
    return lz4.block.decompress(pack.read(f"{model}/{number}"), uncompressed_size=width * height * 4)


class Dib:
    """Blit a top-down 32-bit DIB, scaling only on non-matching displays."""

    def __init__(self):
        user = ctypes.WinDLL("user32")
        gdi = ctypes.WinDLL("gdi32")
        self.acquire = user.GetDC
        self.acquire.argtypes = (wintypes.HWND,)
        self.acquire.restype = wintypes.HDC
        self.release = user.ReleaseDC
        self.release.argtypes = (wintypes.HWND, wintypes.HDC)
        self.mode = gdi.SetStretchBltMode
        self.mode.argtypes = (wintypes.HDC, ctypes.c_int)
        self.origin = gdi.SetBrushOrgEx
        self.origin.argtypes = (wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_void_p)
        self.blit = gdi.StretchDIBits
        self.blit.argtypes = (
            (wintypes.HDC,)
            + (ctypes.c_int,) * 8
            + (ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT, wintypes.DWORD)
        )
        self.blit.restype = ctypes.c_int
        self.headers = [
            struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, w * h * 4, 0, 0, 0, 0) for w, h in SIZES
        ]

    def draw(self, hwnd, dest, model, data):
        sw, sh = SIZES[model]
        dw, dh = dest
        dc = self.acquire(hwnd)
        if not dc:
            return False
        try:
            if (sw, sh) != (dw, dh):
                self.mode(dc, 4)  # HALFTONE
                self.origin(dc, 0, 0, None)
            count = self.blit(dc, 0, 0, dw, dh, 0, 0, sw, sh, data, self.headers[model], 0, 0x00CC0020)
            return count > 0
        finally:
            self.release(hwnd, dc)


class ModelPlayer:
    def __init__(self, root):
        self.root = root
        self.path = Path(__file__).resolve().parent / "art" / "models.zip"
        self.files = FramePack(self.path)
        self.views = {}
        self.enabled = root.settings.animation
        self.backend = None
        self.backend_error = None
        self.targets = ()
        self.meters = {}
        self.timer = None
        self.phase = time.perf_counter()
        self.greeting = None
        self.on_present = None
        self.target_fps = FPS
        self.native = os.name == "nt"
        self.thread = None
        self.stopped = threading.Event()
        self.wake = threading.Event()
        self.dirty = None
        self.failure = None

    @property
    def targets(self):
        return self._targets

    @targets.setter
    def targets(self, value):
        self._targets = value
        backend = getattr(self, "backend", None)
        if backend:
            backend.update(value if self.enabled else ())

    def mount(self, master, model):
        view = tk.Label(master, bg=BACKGROUND, borderwidth=0, highlightthickness=0, padx=0, pady=0)
        self.views[model] = view
        self._resize(model)
        if model == 0:
            view.configure(cursor="hand2" if self.enabled else "arrow")
            view.bind("<Button-1>", self.greet)
        for event in ("<Map>", "<Unmap>"):
            view.bind(event, self._layout_changed, add="+")
        master.bind("<Configure>", self._layout_changed, add="+")
        return view

    def _layout_changed(self, event):
        if self.dirty is None and not self.root._closing:
            self.dirty = self.root.after_idle(self._sync)

    def _resize(self, slot):
        view = self.views[slot]
        dpi = self.root._get_window_scaling()
        scale = dpi
        if slot == 0:
            base = (288, 218)
            if view.master.winfo_height() > 1:
                scale = min(dpi, max(0.43, (view.master.winfo_height() - 85 * dpi) / 218))
        else:
            base = (88, 88)
            if view.master.winfo_width() > 1:
                scale = min(dpi, max(0.50, (view.master.winfo_width() - 146 * dpi) / 95))
        size = tuple(round(x * scale) for x in base)
        if getattr(view, "shape", None) != size:
            view.shape = size
            view.shown = None
            self.show(slot, slot, 0, force=True)

    def show(self, slot, model, number, force=False):
        """Static image and fallback when native playback is unavailable."""
        view = self.views[slot]
        size = view.shape
        if not force and view.shown == (model, number, size):
            return
        image = Image.frombytes("RGB", SIZES[model], pixels(self.files, model, number), "raw", "BGRX")
        if image.size != size:
            image = image.resize(size, Image.Resampling.BILINEAR)
        if getattr(view, "shown", None) is None:
            view.photo = ImageTk.PhotoImage(image, master=view)
            view.configure(image=view.photo)
        else:
            view.photo.paste(image)
        view.shown = (model, number, size)
        if self.on_present is not None:
            self.on_present(slot, number)

    def _sync(self):
        self.dirty = None
        if self.stopped.is_set():
            return
        current = []
        for slot, view in self.views.items():
            if view.winfo_viewable():
                self._resize(slot)
                current.append((slot, view.winfo_id(), view.shape))
        self.targets = tuple(current)
        self.wake.set()

    def greet(self, event):
        now = time.perf_counter()
        if self.enabled and (self.greeting is None or now - self.greeting >= WAVE / FPS):
            self.greeting = now
            if self.backend:
                self.backend.update(self.targets, True)
            self.wake.set()

    def _position(self, slot, now):
        if not slot and self.greeting is not None:
            age = max(0, int((now - self.greeting) * FPS))
            if age < WAVE:
                return 4, age
            return 0, (age - WAVE) % STEPS
        return slot, int(max(0.0, now - self.phase) * FPS) % STEPS

    def _run(self):
        try:
            # Windll releases the GIL for the lifetime of the playback loop.
            try:
                self.backend = Playback(self.path, self.files.index)
                self.backend.update(self.targets if self.enabled else ())
                if self.stopped.is_set():
                    self.backend.stop()
                result = self.backend.run()
                if not result or self.stopped.is_set():
                    return
                self.backend_error = f"{tr('Rendering error (', 'Çizim hatası (')}{result})"
            except (OSError, AttributeError, KeyError) as exc:
                self.backend_error = str(exc)
            self.backend = None
            surface = Dib()
            # Use a separate reader. Decoding never blocks layout on a zip file lock.
            source = FramePack(self.path, self.files.index)
            try:
                self._stream(surface, source)
            finally:
                source.close()
        except Exception as exc:
            self.failure = str(exc)
            self.target_fps = 30
            self.native = False

    def _stream(self, surface, source):
        consecutive_failures = 0
        period = 1.0 / FPS
        next_time = time.perf_counter()
        window_start = next_time
        misses = slow_draws = draws = 0
        self.target_fps = FPS
        while not self.stopped.is_set() and self.native:
            targets = self.targets
            if not self.enabled or not targets:
                self.wake.wait(0.5)
                self.wake.clear()
                window_start = next_time = time.perf_counter()
                misses = slow_draws = draws = 0
                self.target_fps = FPS
                continue
            wait = next_time - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
            if self.stopped.is_set() or not self.enabled or targets is not self.targets:
                continue
            now = time.perf_counter()
            # The timestamp is quantized to the scheduled frame, not delivery jitter.
            step = FPS // self.target_fps
            budget = period * step
            late = int(max(0.0, now - next_time) / budget)
            if late:
                misses += late
                next_time += late * budget
            timestamp = next_time + 0.5 * period
            next_time += budget
            any_drawn = False
            for slot, hwnd, size in targets:
                if self.stopped.is_set() or not self.enabled or targets is not self.targets:
                    break
                model, number = self._position(slot, timestamp)
                data = pixels(source, model, number)
                if not surface.draw(hwnd, size, model, data):
                    continue
                any_drawn = True
                if self.on_present is not None:
                    self.on_present(slot, number)
            # A brief spike should not cause rate flapping. Sustained misses slow
            # playback to every other frame, keeping the motion duration constant.
            done = time.perf_counter()
            draws += 1
            if done - now > period * 0.76:
                slow_draws += 1
            if self.target_fps == FPS and done - window_start >= 2.0:
                if misses >= max(6, draws * 0.12) or slow_draws > draws * 0.22:
                    self.target_fps = FPS // 2
                window_start = done
                misses = slow_draws = draws = 0
            elif self.target_fps != FPS and done - window_start >= 4.0:
                if misses <= 3 and slow_draws <= draws * 0.05:
                    self.target_fps = FPS
                window_start = done
                misses = slow_draws = draws = 0
            consecutive_failures = 0 if any_drawn else consecutive_failures + 1
            if consecutive_failures >= 5:
                raise OSError(tr("Windows drawing surface unavailable", "Windows çizim yüzeyi alınamadı"))

    def meter(self, bar, value):
        if not self.enabled or not self.root.winfo_viewable():
            if abs(bar.get() - value) > 0.0001:
                bar.set(value)
            return
        if abs(bar.get() - value) > 0.0001:
            self.meters[bar] = (time.perf_counter(), bar.get(), value)
            if self.timer is not None:
                self.root.after_cancel(self.timer)
                self.timer = self.root.after(16, self.tick)

    def toggle(self):
        self.enabled = self.root.settings.animation = self.root.motion_var.get()
        if self.backend:
            self.backend.update(self.targets if self.enabled else ())
        self.views[0].configure(cursor="hand2" if self.enabled else "arrow")
        if not self.enabled:
            for bar, (_, _, end) in self.meters.items():
                bar.set(end)
            self.meters.clear()
            self.greeting = None
            self.root.after(50, self._restore_static)
        else:
            self.phase = time.perf_counter()
        self.wake.set()
        self.root.settings.save()
        self.tick()

    def _restore_static(self):
        if not self.enabled and not self.stopped.is_set():
            for slot in self.views:
                self.show(slot, slot, 0, force=True)

    def tick(self):
        if self.timer is not None:
            self.root.after_cancel(self.timer)
            self.timer = None
        if self.stopped.is_set():
            return
        if self.thread is None and self.native:
            self._sync()
            self.thread = threading.Thread(target=self._run, daemon=True, name="PyReader-3D")
            self.thread.start()
        now = time.perf_counter()
        visible = self.root.winfo_viewable()
        fallback = visible and self.enabled and not self.native
        if fallback:
            for slot, view in self.views.items():
                if view.winfo_viewable():
                    self.show(slot, *self._position(slot, now))
        for bar, (start, a, b) in list(self.meters.items()):
            f = min(1.0, max(0.0, (now - start) / 0.36)) if visible else 1.0
            value = a + (b - a) * (1 - (1 - f) ** 3)
            if f == 1 or abs(bar.get() - value) * bar.winfo_width() >= 0.8:
                bar.set(value)
            if f == 1:
                del self.meters[bar]
        delay = 30 if fallback else 16 if self.meters else 350
        self.timer = self.root.after(delay, self.tick)

    def close(self):
        self.stopped.set()
        if self.backend:
            self.backend.stop()
        self.targets = ()
        self.wake.set()
        for handle in (self.timer, self.dirty):
            if handle is not None:
                self.root.after_cancel(handle)
        if self.thread:
            self.thread.join(0.4)
        self.files.close()
