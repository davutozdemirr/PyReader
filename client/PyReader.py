"""PyReader — Modern Python Süreç & Bot Yöneticisi.

Çalışan Python botlarını, betiklerini ve modüllerini gerçek zamanlı izlemek,
incelemek, başlatmak, yeniden başlatmak, duraklatmak ve güvenle sonlandırmak
için tasarlanmış modern masaüstü uygulaması.
"""

from __future__ import annotations

import csv
import ctypes
import functools
import gc
import json
import os
import queue
import re
import shlex
import subprocess
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Any, Callable, Optional

from fleet import Fleet, Gate, atomic_save, clean, path_key, public_row
from hub import Hub
from language import LANGUAGE, OPTIONS, read_language, save_language, tr
from motion import ModelPlayer
from PIL import Image, ImageDraw, ImageTk
from playback import interactive_priority, restore_priority
from telemetry import Resources
from tray import Tray

try:
    import psutil
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        tr(
            "PyReader requires psutil. Run pip install psutil",
            "PyReader için 'psutil' paketi gereklidir. Kurmak için: pip install psutil",
        )
    ) from exc

try:
    import customtkinter as ctk
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        tr(
            "PyReader requires customtkinter. Run pip install customtkinter",
            "PyReader için 'customtkinter' paketi gereklidir. Kurmak için: pip install customtkinter",
        )
    ) from exc


# =============================================================================
# SABİTLER & TEMA
# =============================================================================

APP_NAME = "PyReader"
APP_SUBTITLE = tr("Python Process and Bot Manager", "Python Süreç ve Bot Yöneticisi")
APP_VERSION = "4.2.1"
THEME = {
    "bg_app": "#0a101c",
    "bg_panel": "#111a29",
    "bg_surface": "#152136",
    "bg_elevated": "#1d2b41",
    "bg_hover": "#1b2b42",
    "bg_selected": "#203963",
    "border": "#24334a",
    "border_strong": "#384a63",
    "text": "#f0f5ff",
    "text_dim": "#c3d0e5",
    "text_muted": "#99aac3",
    "blue": "#83b5ff",
    "blue_hover": "#a6cbff",
    "blue_active": "#326be5",
    "blue_active_hover": "#437dfb",
    "blue_dim": "#1a3454",
    "lavender": "#ba9aff",
    "green": "#62e0b0",
    "green_hover": "#90f4ce",
    "green_dim": "#10352e",
    "teal": "#47dddc",
    "yellow": "#ffcb78",
    "yellow_dim": "#392f20",
    "peach": "#ffa581",
    "red": "#ff8696",
    "red_hover": "#ffa1ac",
    "red_dim": "#38202e",
    "mauve": "#daacff",
    "dark_ink": "#0a1320",
}

IS_WINDOWS = os.name == "nt"

# Windows öncelik sınıfları -> Türkçe etiketler
PRIORITY_LABELS: dict[int, str] = {}
PRIORITY_OPTIONS: list[tuple[str, int]] = []
if IS_WINDOWS:
    _prio_pairs = [
        (tr("Low (Idle)", "Düşük (Idle)"), getattr(psutil, "IDLE_PRIORITY_CLASS", 64)),
        (tr("Below normal", "Normal Altı"), getattr(psutil, "BELOW_NORMAL_PRIORITY_CLASS", 16384)),
        ("Normal", getattr(psutil, "NORMAL_PRIORITY_CLASS", 32)),
        (tr("Above normal", "Normal Üstü"), getattr(psutil, "ABOVE_NORMAL_PRIORITY_CLASS", 32768)),
        (tr("High", "Yüksek"), getattr(psutil, "HIGH_PRIORITY_CLASS", 128)),
    ]
    PRIORITY_OPTIONS = _prio_pairs
    PRIORITY_LABELS = {val: label for label, val in _prio_pairs}
    PRIORITY_LABELS[getattr(psutil, "REALTIME_PRIORITY_CLASS", 256)] = tr("Real time", "Gerçek Zamanlı")

STATUS_TR = {
    "running": tr("Running", "Çalışıyor"),
    "sleeping": tr("Sleeping", "Uyuyor"),
    "stopped": tr("Paused", "Duraklatıldı"),
    "disk-sleep": tr("Waiting for disk", "Disk Bekliyor"),
    "zombie": tr("Zombie", "Zombi"),
    "dead": tr("Exited", "Sonlandı"),
    "idle": tr("Idle", "Boşta"),
    "waking": tr("Waking", "Uyanıyor"),
    "parked": tr("Waiting", "Beklemede"),
}

REFRESH_OPTIONS = {
    tr("1 s", "1 sn"): 1000,
    tr("2 s", "2 sn"): 2000,
    tr("5 s", "5 sn"): 5000,
    tr("10 s", "10 sn"): 10000,
}

CATEGORY_FILTERS = (
    tr("All", "Tümü"),
    tr("Bot / Script", "Bot / Betik"),
    tr("Module", "Modül"),
    tr("Other", "Diğer"),
)

# Python CLI bayrakları (sonraki argümanı tüketenler ve tek başına olanlar)
_PY_FLAGS_WITH_ARG = {"-W", "-X", "--check-hash-based-pycs"}
_PY_SINGLE_FLAGS = {
    "-b",
    "-bb",
    "-B",
    "-d",
    "-E",
    "-h",
    "--help",
    "-i",
    "-I",
    "-O",
    "-OO",
    "-P",
    "-q",
    "-s",
    "-S",
    "-u",
    "-v",
    "-vv",
    "-V",
    "--version",
    "-x",
    "--help-env",
    "--help-xoptions",
    "--help-all",
}


# =============================================================================
# YARDIMCI BİÇİMLENDİRME FONKSİYONLARI
# =============================================================================


def percent(value, digits):
    number = f"{value:.{digits}f}"
    return tr(number + "%", "%" + number)


def format_bytes(num_bytes: int | float) -> str:
    """Bayt değerini okunaklı MB / GB biçimine çevirir."""
    if num_bytes <= 0:
        return "0.0 MB"
    mb = num_bytes / (1024 * 1024)
    if mb >= 1024:
        return f"{mb / 1024:.2f} GB"
    return f"{mb:.1f} MB"


def format_uptime(seconds: float) -> str:
    """Saniye cinsinden çalışma süresini kompakt formata çevirir."""
    total = max(0, int(seconds))
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    if days > 0:
        return f"{days}{tr('d', 'g')} {hours:02d}:{minutes:02d}"
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def format_timestamp(ts: float) -> str:
    if not ts:
        return "-"
    try:
        return datetime.fromtimestamp(ts).strftime("%d.%m.%Y %H:%M:%S")
    except (OSError, ValueError, OverflowError):
        return "-"


_HOME_DIR_STR = str(Path.home())
_HOME_DIR_LOW = _HOME_DIR_STR.lower()


def shorten_path(path_str: str, max_len: int = 44) -> str:
    """Kullanıcı ev dizinini '~' ile kısaltır ve tablo için okunaklı yol üretir."""
    if not path_str:
        return "-"
    clean = os.path.normpath(path_str)
    if clean.lower().startswith(_HOME_DIR_LOW):
        clean = "~" + clean[len(_HOME_DIR_STR) :]
    if len(clean) <= max_len:
        return clean
    parts = Path(clean).parts
    if len(parts) >= 3:
        tail = os.path.join("…", *parts[-2:])
        if len(tail) <= max_len:
            return tail
    return "…" + clean[-(max_len - 1) :]


def is_python_process_name(name: str) -> bool:
    """Verilen yürütülebilir dosya adının bir Python yorumlayıcısı olup olmadığını kontrol eder."""
    low = (name or "").strip().lower()
    if not low:
        return False
    if low in (
        "python.exe",
        "pythonw.exe",
        "py.exe",
        "pyw.exe",
        "python",
        "pythonw",
        "python3",
        "python3.exe",
        "python3w.exe",
    ):
        return True
    if "pycharm" in low or "pylance" in low or "pyls" in low:
        return False
    return bool(re.match(r"^python(\d+(\.\d+)*)?w?(\.exe)?$", low))


def detect_python_env(exe_path: str, cmd0: str = "") -> str:
    """Python yolundan sanal ortam (venv, conda, uv, poetry) veya global sürümü tespit eder."""
    candidate = exe_path or cmd0
    if not candidate:
        return tr("Unknown", "Bilinmiyor")
    norm = candidate.replace("\\", "/")
    parts = [p for p in norm.split("/") if p]
    low_parts = [p.lower() for p in parts]

    # Conda kontrolü
    for idx, part in enumerate(low_parts):
        if part == "envs" and idx + 1 < len(parts):
            return f"Conda ({parts[idx + 1]})"
        if "anaconda" in part or "miniconda" in part or "miniforge" in part:
            return "Conda (base)"

    # Venv / pyvenv.cfg kontrolü
    try:
        exe_dir = Path(candidate).resolve().parent
        # Windows: <env>/Scripts/python.exe -> parent is <env>
        # Unix: <env>/bin/python -> parent is <env>
        env_root = exe_dir.parent if exe_dir.name.lower() in ("scripts", "bin") else exe_dir
        if (env_root / "pyvenv.cfg").exists():
            # Proje adı + venv adı daha açıklayıcı olur
            env_name = env_root.name
            if env_name.lower() in (".venv", "venv", "env") and env_root.parent.name:
                return f"venv ({env_root.parent.name}/{env_name})"
            return f"venv ({env_name})"
    except OSError:
        pass

    # Yol içinde standart Python3XX klasörü arama
    for part in reversed(parts[:-1]):
        m = re.match(r"^python(\d)(\d+)$", part, re.IGNORECASE)
        if m:
            return f"Global Python {m.group(1)}.{m.group(2)}"
        if "windowsapps" in part.lower():
            return "Store Python"

    if Path(candidate).name.lower() in ("py.exe", "pyw.exe"):
        return "Python Launcher"

    return "Global Python"


def parse_python_command(cmdline: list[str], cwd: str, proc_name: str) -> tuple[str, str, str]:
    """Komut satırından (görünen_ad, kategori, betik_tam_yolu) üçlüsünü çıkarır.

    Kategoriler: 'bot', 'module', 'other'
    """
    if not cmdline:
        low_name = (proc_name or "").lower()
        if low_name in ("py.exe", "pyw.exe"):
            return (tr("Python Launcher (py)", "Python Başlatıcı (py)"), "other", "")
        return (tr("Restricted / Background", "Erişim Kısıtlı / Arka Plan"), "other", "")

    args = cmdline[1:]
    if not args:
        low_name = (proc_name or "").lower()
        if "pythonw" in low_name:
            return (tr("Windowless Python (pythonw)", "Sessiz Python (pythonw)"), "other", "")
        return (tr("Interactive (REPL)", "Etkileşimli (REPL)"), "other", "")

    i = 0
    while i < len(args):
        arg = args[i]
        if not arg:
            i += 1
            continue

        # py.exe sürüm seçici (-3, -3.14, -3.14-64)
        if (proc_name or "").lower() in ("py.exe", "pyw.exe") and re.match(r"^-\d+(\.\d+)?(-\d+)?$", arg):
            i += 1
            continue

        if arg == "-m":
            if i + 1 < len(args):
                mod = args[i + 1]
                return (f"-m {mod}", "module", "")
            return (tr("Module (-m)", "Modül (-m)"), "module", "")

        if arg == "-c":
            return (tr("Inline code (-c)", "Satır içi kod (-c)"), "other", "")

        if arg in _PY_FLAGS_WITH_ARG:
            i += 2
            continue

        if arg.startswith("-W") or arg.startswith("-X") or arg.startswith("--check-hash"):
            i += 1
            continue

        if arg in _PY_SINGLE_FLAGS or (arg.startswith("-") and len(arg) <= 4 and arg[1:].isalpha()):
            i += 1
            continue

        if arg == "-":
            return (tr("Standard input (stdin)", "Standart Girdi (stdin)"), "other", "")

        # İlk konumsal argüman -> betik veya çalıştırılan dosya
        raw_target = arg.strip('"').strip("'")
        resolved = raw_target
        if cwd and not os.path.isabs(raw_target):
            candidate = os.path.normpath(os.path.join(cwd, raw_target))
            if os.path.exists(candidate):
                resolved = candidate

        base = os.path.basename(raw_target) or raw_target
        lower_base = base.lower()
        if lower_base.endswith((".py", ".pyw", ".pyc", ".pyz")):
            return (base, "bot", resolved)

        # venv/Scripts içindeki uzantısız/script araçları (pytest, uvicorn, jupyter vb.)
        if os.path.isfile(resolved):
            return (base, "bot", resolved)

        return (base, "other", resolved if os.path.exists(resolved) else "")

    return (tr("Interactive (REPL)", "Etkileşimli (REPL)"), "other", "")


ART = Path(__file__).resolve().parent / "art"
FROZEN = bool(getattr(sys, "frozen", False))


def is_reader(exe: str | Path) -> bool:
    if not FROZEN:
        return False
    try:
        return os.path.samefile(exe, sys.executable)
    except OSError:
        return False


def system_python(windowless: bool = False) -> str:
    """Keep external scripts separate from the PyInstaller runtime."""
    if not FROZEN:
        current = Path(sys.executable)
        if IS_WINDOWS:
            alt = current.with_name("pythonw.exe" if windowless else "python.exe")
            if alt.is_file():
                return str(alt)
        return str(current)

    candidates = []
    for name in ("python.exe", "python3.exe"):
        # PATH only. Never search for executables relative to the opened file.
        for item in os.get_exec_path():
            root = Path(os.path.expandvars(item.strip('"')))
            if root.is_absolute() and "windowsapps" not in str(root).lower():
                candidates.append(root / name)
    if IS_WINDOWS:
        import winreg

        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, r"Software\Python\PythonCore") as key:
                    versions = [winreg.EnumKey(key, i) for i in range(winreg.QueryInfoKey(key)[0])]
                    versions.sort(key=lambda s: tuple(map(int, re.findall(r"\d+", s))), reverse=True)
                    for version in versions:
                        try:
                            with winreg.OpenKey(key, version + r"\InstallPath") as sub:
                                candidates.append(Path(winreg.QueryValue(sub, "")) / "python.exe")
                        except OSError:
                            continue
            except OSError:
                continue
    for candidate in candidates:
        if candidate.is_file() and not is_reader(candidate):
            pyw = candidate.with_name("pythonw.exe")
            return str(pyw if windowless and pyw.is_file() else candidate)
    return ""


_spawn_lock = threading.Lock()


def spawn_external(command, **kw):
    """Avoid loading DLLs of the bundled Python into a different interpreter."""
    if not (IS_WINDOWS and FROZEN):
        return subprocess.Popen(command, **kw)
    with _spawn_lock:
        setdll = ctypes.windll.kernel32.SetDllDirectoryW
        setdll.argtypes = [ctypes.c_wchar_p]
        env = kw.pop("env", os.environ.copy())
        for k in ("TCL_LIBRARY", "TK_LIBRARY"):
            if env.get(k, "").lower().startswith(sys._MEIPASS.lower()):
                del env[k]
        env["PATH"] = os.pathsep.join(
            s for s in os.get_exec_path() if not s.lower().startswith(sys._MEIPASS.lower())
        )
        try:
            setdll(None)
            return subprocess.Popen(command, env=env, **kw)
        finally:
            setdll(sys._MEIPASS)


def configure_changed(widget, **options):
    if getattr(widget, "_last_pyreader_options", None) != options:
        widget.configure(**options)
        widget._last_pyreader_options = options


def icon(name, color="#c4d2e9", size=16):
    """Native-scale line icons for consistent buttons across Windows fonts."""
    canvas = Image.new("RGBA", (96, 96))
    pen = ImageDraw.Draw(canvas)

    def line(*pts, width=2.0):
        points = [(x * 4, y * 4) for x, y in zip(pts[::2], pts[1::2])]
        pen.line(points, fill=color, width=round(width * 4), joint="curve")
        for x, y in [points[0], points[-1]]:
            r = round(width * 2) - 1
            pen.ellipse((x - r, y - r, x + r, y + r), fill=color)

    if name == "plus":
        line(4, 12, 20, 12)
        line(12, 4, 12, 20)
    elif name == "search":
        pen.ellipse((9, 9, 70, 70), outline=color, width=8)
        line(16, 16, 21, 21)
    elif name == "download":
        line(12, 3, 12, 15)
        line(7, 10, 12, 15, 17, 10)
        line(4, 15, 4, 20, 20, 20, 20, 15)
    elif name == "refresh":
        pen.arc((11, 11, 85, 85), -45, 285, fill=color, width=8)
        line(20, 3, 20, 9, 14, 9)
    elif name == "panel":
        pen.rounded_rectangle((7, 13, 89, 83), radius=13, outline=color, width=8)
        line(15, 4, 15, 20)
    elif name == "stop":
        pen.rounded_rectangle((17, 17, 79, 79), radius=10, outline=color, width=8)
    elif name == "cross":
        line(6, 6, 18, 18)
        line(18, 6, 6, 18)
    elif name == "tree":
        line(12, 4, 12, 11)
        line(5, 15, 5, 11, 19, 11, 19, 15)
        for x, y in [(12, 4), (5, 18), (19, 18)]:
            pen.rounded_rectangle((4 * x - 11, 4 * y - 11, 4 * x + 11, 4 * y + 11), radius=5, fill=color)
    elif name == "folder":
        line(2, 19, 2, 5, 9, 5, 12, 8, 22, 8, 22, 19, 2, 19)
    elif name == "copy":
        pen.rounded_rectangle((33, 33, 84, 84), radius=7, outline=color, width=8)
        line(4, 15, 4, 4, 15, 4)
    return ctk.CTkImage(light_image=canvas, size=(size, size))


class ProcessTable(tk.Canvas):
    """Virtualized table with stable selection by PID and creation time."""

    specs = (
        ("name", tr("Script / Bot", "Betik / Bot"), 215),
        ("pid", "PID", 72),
        ("status", tr("Status", "Durum"), 108),
        ("cpu", "CPU +", 72),
        ("ram", "RAM +", 108),
        ("uptime", tr("Uptime", "Süre"), 87),
        ("group", tr("Group", "Grup"), 126),
        ("env", tr("Environment", "Ortam"), 118),
        ("folder", tr("Folder", "Klasör"), 175),
    )

    def __init__(self, master, app):
        super().__init__(
            master, bg=THEME["bg_panel"], width=1, height=1, bd=0, highlightthickness=0, takefocus=True
        )
        self.app = app
        self.rows = []
        self.ids = []
        self.selected = set()
        self.anchor_id = self.cursor_id = None
        self.hover = ""
        self.top = self.offset = 0
        self.widths = {}
        self.edges = []
        self.drag = None
        self.draw_id = None
        self.scale = 0
        self.scroll = ctk.CTkScrollbar(
            master,
            orientation="vertical",
            command=self.yview,
            fg_color="transparent",
            button_color=THEME["border_strong"],
            button_hover_color=THEME["text_muted"],
            width=12,
        )
        self.scroll.grid(row=0, column=1, sticky="ns", padx=(1, 4), pady=7)
        self.hscroll = ctk.CTkScrollbar(
            master,
            orientation="horizontal",
            command=self.xview,
            fg_color="transparent",
            button_color=THEME["border_strong"],
            button_hover_color=THEME["text_muted"],
            height=11,
        )
        self.hscroll.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 4))
        self.bind("<Configure>", lambda e: self.schedule())
        self.bind("<Motion>", self.motion)
        self.bind("<Leave>", lambda e: self.set_hover(""))
        self.bind("<ButtonPress-1>", self.press)
        self.bind("<B1-Motion>", self.drag_column)
        self.bind("<ButtonRelease-1>", lambda e: setattr(self, "drag", None))
        self.bind("<MouseWheel>", self.wheel)
        self.bind("<KeyPress>", self.key)
        self.recalc()

    def recalc(self):
        scale = self.app._get_window_scaling()
        if self.scale != scale:
            self.scale = scale
            self.header = round(39 * scale)
            self.row_h = round(40 * scale)
            self.bodyfont = tkfont.Font(family="Segoe UI", size=-round(13 * scale))
            self.strong = tkfont.Font(family="Segoe UI Semibold", size=-round(13 * scale))
            self.small = tkfont.Font(family="Segoe UI Semibold", size=-round(12 * scale))
            self.mono = tkfont.Font(family="Consolas", size=-round(13 * scale))
            self.fit.cache_clear()
        self.page = max(1, (self.winfo_height() - self.header) // self.row_h)
        self.top = max(0, min(self.top, len(self.rows) - self.page))
        self.total = 0
        self.edges = []
        for cid, name, width in self.specs:
            self.total += round(self.widths.get(cid, width) * scale)
            self.edges.append(self.total)
        w = self.winfo_width()
        if self.total < w:
            extra = w - self.total
            self.edges = [r + int(extra * 0.53) for r in self.edges]
            self.edges[-1] = self.total = w
        self.offset = max(0, min(self.offset, self.total - w))

    def schedule(self):
        if self.draw_id is None:
            self.draw_id = self.after_idle(self.paint)

    def set_data(self, records):
        previous = {r.pid: r.create_time for r in self.rows if str(r.pid) in self.selected}
        self.rows = records
        self.ids = [str(r.pid) for r in records]
        self.maxram = max((r.tree_ram for r in records), default=0) or 1
        self.select({str(r.pid) for r in records if previous.get(r.pid) == r.create_time})
        self.schedule()

    def select(self, values):
        if self.selected != values:
            self.selected = values
            self.event_generate("<<TreeviewSelect>>", when="tail")
            self.schedule()

    def selection(self):
        return tuple(i for i in self.ids if i in self.selected)

    def selection_set(self, *items):
        self.anchor_id = self.cursor_id = items[0] if items else None
        self.select(set(items).intersection(self.ids))

    def identify_row(self, y):
        idx = (y - self.header) // self.row_h + self.top
        return self.ids[idx] if y >= self.header and 0 <= idx < len(self.ids) else ""

    def set_hover(self, iid):
        if iid != self.hover:
            self.hover = iid
            self.schedule()

    def hit(self, x):
        for i, edge in enumerate(self.edges):
            d = edge - self.offset - x
            if d >= -4:
                return self.specs[i][0], abs(d) <= 4
        return None, False

    def motion(self, e):
        self.set_hover(self.identify_row(e.y))
        self.configure(
            cursor=("sb_h_double_arrow" if self.hit(e.x)[1] else "hand2")
            if e.y < self.header
            else "arrow"
        )

    def drag_column(self, e):
        if self.drag:
            col, x, w = self.drag
            self.widths[col] = max(66, w + (e.x_root - x) / self.scale)
            self.schedule()

    def press(self, e):
        self.focus_set()
        if e.y < self.header:
            col, resize = self.hit(e.x)
            if resize:
                idx = next(i for i, c in enumerate(self.specs) if c[0] == col)
                w = self.edges[idx] - (self.edges[idx - 1] if idx else 0)
                self.drag = (col, e.x_root, w / self.scale)
            elif col:
                self.app._sort_by(col)
            return
        self.choose(self.identify_row(e.y), e.state)

    def choose(self, iid, state):
        if not iid:
            self.selection_set()
        elif state & 1 and self.anchor_id in self.ids:
            a, b = sorted((self.ids.index(iid), self.ids.index(self.anchor_id)))
            self.select(set(self.ids[a : b + 1]) | (self.selected if state & 4 else set()))
        elif state & 4:
            self.anchor_id = iid
            self.select(self.selected ^ {iid})
        else:
            self.selection_set(iid)
        self.cursor_id = iid

    def key(self, e):
        if e.keysym == "Escape":
            self.selection_set()
        if e.keysym == "a" and e.state & 4:
            self.select(set(self.ids))
            return "break"
        if not self.ids:
            return
        jumps = {
            "Up": -1,
            "Down": 1,
            "Prior": -self.page,
            "Next": self.page,
            "Home": -len(self.ids),
            "End": len(self.ids),
        }
        if e.keysym in jumps:
            i = self.ids.index(self.cursor_id) if self.cursor_id in self.ids else -1
            i = max(0, min(len(self.ids) - 1, i + jumps[e.keysym]))
            self.top = max(0, min(i, max(self.top, i - self.page + 1)))
            self.choose(self.ids[i], e.state)
            self.schedule()
            return "break"
        if e.keysym in ("Left", "Right"):
            self.xview("scroll", 1 if e.keysym == "Right" else -1, "units")

    def wheel(self, e):
        if e.state & 1:
            self.xview("scroll", -1 if e.delta > 0 else 1, "units")
        else:
            self.yview("scroll", -3 if e.delta > 0 else 3, "units")
            self.set_hover(self.identify_row(e.y))
        return "break"

    def yview(self, cmd, value, unit=None):
        self.top = (
            round(float(value) * len(self.rows))
            if cmd == "moveto"
            else self.top + int(value) * (self.page if unit == "pages" else 1)
        )
        self.top = max(0, min(self.top, len(self.rows) - self.page))
        self.schedule()

    def xview(self, cmd, value, unit=None):
        self.offset = (
            round(float(value) * self.total)
            if cmd == "moveto"
            else self.offset + int(value) * (self.winfo_width() if unit == "pages" else 60)
        )
        self.schedule()

    @functools.lru_cache(maxsize=2048)
    def fit(self, text, width, fontname):
        font = getattr(self, fontname)
        text = text.replace("\n", " ").replace("\r", " ")
        if font.measure(text) <= width:
            return text
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if font.measure(text[:mid] + "…") <= width:
                lo = mid
            else:
                hi = mid - 1
        return text[:lo] + "…"

    def paint(self):
        self.draw_id = None
        self.recalc()
        w = self.winfo_width()
        if w < 5:
            return
        num = max(1, len(self.rows))
        vposition = (self.top / num, min(1.0, (self.top + self.page) / num))
        if getattr(self, "_vposition", None) != vposition:
            self._vposition = vposition
            self.scroll.set(*vposition)
        hposition = (self.offset / self.total, (self.offset + w) / self.total) if self.total > w else ()
        if getattr(self, "_hposition", None) != hposition:
            self._hposition = hposition
            if hposition:
                self.hscroll.grid()
                self.hscroll.set(*hposition)
            else:
                self.hscroll.grid_remove()
        layout = (
            w,
            self.scale,
            self.offset,
            tuple(self.edges),
            self.page,
            len(self.rows[self.top : self.top + self.page + 1]),
        )
        if getattr(self, "_draw_layout", None) != layout:
            self._draw_layout = layout
            self._objects = []
            self.delete("all")
        index = 0

        def draw(kind, *coords, **style):
            nonlocal index
            if index == len(self._objects):
                obj = getattr(self, "create_" + kind)(*coords, **style)
            else:
                obj, old_coords, old_style = self._objects[index]
                if old_coords != coords:
                    self.coords(obj, *coords)
                if old_style != style:
                    self.itemconfigure(obj, **style)
            state = (obj, coords, style)
            if index < len(self._objects):
                self._objects[index] = state
            else:
                self._objects.append(state)
            index += 1

        q = self.scale
        left = [s - self.offset for s in [0] + self.edges[:-1]]
        right = [s - self.offset for s in self.edges]

        def rect(x, y, x2, y2, color):
            draw("rectangle", x, y, x2, y2, fill=color, width=0)

        def cell(i, y, content, color, font="bodyfont", margin=12):
            x = left[i] + round(margin * q)
            if x > w or right[i] < 0:
                return
            label = self.fit(str(content), int(right[i] - x - 8 * q), font)
            draw("text", x, y, anchor="w", text=label, font=getattr(self, font), fill=color)

        rect(0, 0, w, self.header, "#162237")
        for i, (cid, label, _) in enumerate(self.specs):
            active = cid == self.app._sort_col
            if active:
                label += "  ↓" if self.app._sort_reverse else "  ↑"
            cell(i, self.header // 2, label, THEME["blue"] if active else "#9eafc8", "small")
        rect(0, self.header - 1, w, self.header, THEME["border"])
        for j, rec in enumerate(self.rows[self.top : self.top + self.page + 1]):
            top = self.header + j * self.row_h
            mid = top + self.row_h // 2
            iid = str(rec.pid)
            selected = iid in self.selected
            background = (
                THEME["bg_selected"]
                if selected
                else THEME["bg_hover"]
                if iid == self.hover
                else THEME["bg_panel"]
            )
            rect(0, top, w, top + self.row_h, background)
            rect(0, top, 3 * q, top + self.row_h, THEME["blue"] if selected else background)
            rect(0, top + self.row_h - 1, w, top + self.row_h, "#1e2c41")
            tint = {"bot": THEME["blue"], "module": THEME["lavender"]}.get(rec.category, THEME["teal"])
            if right[0] > 0:
                x = left[0] + 21 * q
                draw(
                    "text",
                    x,
                    mid,
                    text={"bot": "‹›", "module": "◇"}.get(rec.category, ">_"),
                    fill=tint,
                    font=("Consolas", -round(16 * q), "bold"),
                )
            cell(0, mid, rec.display_name, THEME["text"], "strong", 38)
            cell(1, mid, rec.pid, THEME["text_muted"], "mono")
            status_color = (
                THEME["yellow"]
                if rec.status == "stopped"
                else THEME["teal"]
                if rec.is_windowless
                else THEME["green"]
            )
            status = self.app.row_status(rec)
            if status != rec.status_label:
                status_color = THEME["yellow"]
            x = left[2] + 15 * q
            draw("oval", x - 3 * q, mid - 3 * q, x + 3 * q, mid + 3 * q, fill=status_color, width=0)
            cell(2, mid, status, status_color, "small", 26)
            cell(
                3,
                mid,
                f"{rec.tree_cpu:.1f}%",
                THEME["peach"] if rec.tree_cpu >= 25 else THEME["text_dim"],
            )
            cell(
                4,
                mid - 3 * q,
                ("~" if rec.estimated else "") + format_bytes(rec.tree_ram),
                "#d2c1ff",
                "strong",
            )
            x = left[4] + 12 * q
            span = min(76 * q, right[4] - x - 10 * q)
            rect(x, mid + 10 * q, x + span, mid + 12 * q, "#2b344e")
            rect(x, mid + 10 * q, x + span * rec.tree_ram / self.maxram, mid + 12 * q, "#9981f4")
            cell(5, mid, format_uptime(rec.uptime_seconds), THEME["text_dim"], "mono")
            cell(6, mid, self.app.record_group(rec), THEME["text_dim"])
            cell(7, mid, rec.env_label, THEME["text_muted"])
            cell(8, mid, rec.folder_label, THEME["text_muted"])


def find_project_python(script_path: str, windowless: bool = False) -> str:
    """Verilen betiğin bulunduğu klasör/üst klasörlerde .venv varsa yorumlayıcısını döner."""
    exe_name = (
        "pythonw.exe" if (IS_WINDOWS and windowless) else ("python.exe" if IS_WINDOWS else "python")
    )
    try:
        start_dir = Path(script_path).resolve().parent
        # En fazla 3 üst dizine kadar .venv / venv ara
        for candidate_root in [start_dir, *list(start_dir.parents)[:3]]:
            for env_folder in (".venv", "venv", "env"):
                sub = "Scripts" if IS_WINDOWS else "bin"
                py_path = candidate_root / env_folder / sub / exe_name
                if py_path.is_file():
                    return str(py_path)
    except OSError:
        pass

    return system_python(windowless)


# =============================================================================
# AYARLARIN KALICILIĞI
# =============================================================================


@dataclass
class AppSettings:
    geometry: str = "1420x850"
    animation: bool = True
    refresh_interval_ms: int = 2000
    auto_refresh: bool = True
    sort_col: str = "ram"
    sort_reverse: bool = True
    hide_launchers: bool = True
    show_inspector: bool = True
    recent_scripts: list[dict[str, Any]] = field(default_factory=list)

    @staticmethod
    def _config_path() -> Path:
        base = os.environ.get("LOCALAPPDATA")
        if base:
            return Path(base) / "PyReader" / "settings.json"
        return Path.home() / ".pyreader" / "settings.json"

    @staticmethod
    def safe_recent(rows):
        return [
            {k: v for k, v in row.items() if k in {"path", "cwd", "background", "python_exe"}}
            for row in rows
            if isinstance(row, dict) and row.get("path")
        ][:8]

    @classmethod
    def load(cls) -> "AppSettings":
        path = cls._config_path()
        try:
            if path.is_file():
                data = json.loads(path.read_text(encoding="utf-8"))
                return cls(
                    geometry=str(data.get("geometry", "1420x850")),
                    animation=bool(data.get("animation", True)),
                    refresh_interval_ms=max(500, min(60000, int(data.get("refresh_interval_ms", 2000)))),
                    auto_refresh=bool(data.get("auto_refresh", True)),
                    sort_col=str(data.get("sort_col", "ram")),
                    sort_reverse=bool(data.get("sort_reverse", True)),
                    hide_launchers=bool(data.get("hide_launchers", True)),
                    show_inspector=bool(data.get("show_inspector", True)),
                    recent_scripts=cls.safe_recent(data.get("recent_scripts", [])),
                )
        except Exception:
            pass
        return cls()

    def save(self) -> None:
        path = self._config_path()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "geometry": self.geometry,
                "animation": self.animation,
                "refresh_interval_ms": self.refresh_interval_ms,
                "auto_refresh": self.auto_refresh,
                "sort_col": self.sort_col,
                "sort_reverse": self.sort_reverse,
                "hide_launchers": self.hide_launchers,
                "show_inspector": self.show_inspector,
                "recent_scripts": self.safe_recent(self.recent_scripts),
            }
            atomic_save(path, payload)
        except OSError:
            pass

    def remember_script(self, path: str, args: str, cwd: str, background: bool, python_exe: str) -> None:
        entry = {
            "path": path,
            "cwd": cwd,
            "background": background,
            "python_exe": python_exe,
        }
        self.recent_scripts = [item for item in self.recent_scripts if item.get("path") != path]
        self.recent_scripts.insert(0, entry)
        self.recent_scripts = self.recent_scripts[:8]
        self.save()


# =============================================================================
# VERİ MODELLERİ
# =============================================================================


@dataclass(frozen=True)
class ProcessRecord:
    pid: int
    ppid: int
    create_time: float
    name: str
    display_name: str
    category: str  # 'bot' | 'module' | 'other'
    script_path: str
    folder_label: str
    cmdline: tuple[str, ...]
    cmdline_str: str
    cwd: str
    exe: str
    env_label: str
    is_windowless: bool
    status: str
    status_label: str
    cpu_percent: float
    ram_bytes: int
    ram_private_bytes: int
    ram_percent: float
    uptime_seconds: float
    num_threads: int
    num_handles: int
    priority_value: Optional[int]
    priority_label: str
    children_count: int
    is_launcher_stub: bool
    access_denied: bool

    tree_cpu: float = 0
    tree_ram: int = 0
    estimated: bool = False
    billed_children: int = 0


@dataclass(frozen=True)
class ProcessDetail:
    pid: int
    parent_name: str
    io_read_bytes: int
    io_write_bytes: int
    children: tuple[dict[str, Any], ...]
    connections: tuple[dict[str, Any], ...]
    network: bool = True


@dataclass(frozen=True)
class LifecycleEvent:
    timestamp: str
    kind: str  # 'start' | 'exit' | 'action' | 'error'
    message: str


@dataclass(frozen=True)
class ScanSnapshot:
    timestamp: float
    records: tuple[ProcessRecord, ...]
    total_ram_bytes: int
    system_ram_used: int
    system_ram_total: int
    system_ram_percent: float
    total_cpu_percent: float
    system_cpu_percent: float
    logical_cpus: int
    detail: Optional[ProcessDetail]
    events: tuple[LifecycleEvent, ...]


# =============================================================================
# WINDOWS HIZLI SÜREÇ ANLIK GÖRÜNTÜSÜ (CreateToolhelp32Snapshot — ~10 ms)
# =============================================================================

if IS_WINDOWS:
    from ctypes import wintypes

    _TH32CS_SNAPPROCESS = 0x00000002
    _INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    class _PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    _k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    _k32.Process32FirstW.restype = wintypes.BOOL
    _k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    _k32.Process32NextW.restype = wintypes.BOOL
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _k32.CloseHandle.restype = wintypes.BOOL


def _snapshot_all_processes() -> dict[int, tuple[int, int, str]]:
    """Tüm OS süreçleri için {pid: (ppid, thread_count, exe_name)} haritası döner."""
    if IS_WINDOWS:
        result: dict[int, tuple[int, int, str]] = {}
        snap = _k32.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
        if snap and snap != _INVALID_HANDLE_VALUE:
            try:
                pe = _PROCESSENTRY32W()
                pe.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
                if _k32.Process32FirstW(snap, ctypes.byref(pe)):
                    while True:
                        result[int(pe.th32ProcessID)] = (
                            int(pe.th32ParentProcessID),
                            int(pe.cntThreads),
                            str(pe.szExeFile),
                        )
                        if not _k32.Process32NextW(snap, ctypes.byref(pe)):
                            break
                return result
            finally:
                _k32.CloseHandle(snap)

    # Windows dışı veya fallback
    fallback: dict[int, tuple[int, int, str]] = {}
    for p in psutil.process_iter(["pid", "ppid", "name", "num_threads"]):
        try:
            fallback[int(p.info["pid"])] = (
                int(p.info["ppid"] or 0),
                int(p.info["num_threads"] or 0),
                str(p.info["name"] or ""),
            )
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return fallback


# =============================================================================
# ARKA PLAN SÜREÇ MOTORU (İş Parçacığı Güvenli & Yüksek Performanslı)
# =============================================================================


GATE = Gate(parse_python_command, is_python_process_name, _snapshot_all_processes)


class ProcessEngine:
    """psutil + Win32 Toolhelp tabanlı Python süreç tarayıcısı ve yöneticisi."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc_cache: dict[tuple[int, float], psutil.Process] = {}
        self._meta_cache: dict[tuple[int, float], dict[str, Any]] = {}
        self._suspended_pids: set[int] = set()
        self._prev_known: dict[tuple[int, float], str] = {}
        self._initialized = False
        self._logical_cpus = max(1, psutil.cpu_count(logical=True) or 1)
        self._own_pids = self._detect_own_pids()

        self.resources = Resources(self._logical_cpus)
        # Gerçek zamanlı grafik geçmişleri (boş başlar — başlangıçta sahte 0 sıçraması olmaz)
        self.global_cpu_history: deque[float] = deque(maxlen=48)
        self.global_ram_history: deque[float] = deque(maxlen=48)
        self.pid_history: dict[int, deque[tuple[float, float]]] = {}

        # Sistem CPU başlangıç ısınması
        try:
            psutil.cpu_percent(interval=None)
        except Exception:
            pass

    @staticmethod
    def _detect_own_pids() -> set[int]:
        """PyReader'ın kendisini ve onu başlatan py.exe/venv başlatıcı üst sürecini hariç tutar."""
        own_pid = os.getpid()
        excluded = {own_pid}
        try:
            self_script = os.path.normcase(os.path.abspath(__file__))
        except Exception:
            self_script = ""

        try:
            cur = psutil.Process(own_pid)
            for _ in range(3):
                parent = cur.parent()
                if not parent:
                    break
                if is_python_process_name(parent.name()):
                    try:
                        p_cmd = parent.cmdline()
                    except (psutil.AccessDenied, psutil.NoSuchProcess):
                        p_cmd = []
                    joined = os.path.normcase(" ".join(p_cmd))
                    if self_script and (self_script in joined or os.path.basename(self_script) in joined):
                        excluded.add(parent.pid)
                        cur = parent
                        continue
                break
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            pass
        return excluded

    def scan(self, inspect_pid: Optional[int] = None, *, network: bool = True) -> ScanSnapshot:
        """Tüm Python süreçlerini tarar ve seçili PID detaylarını toplar."""
        now = time.time()
        all_os_procs = _snapshot_all_processes()

        # Tüm OS süreçleri için ppid -> [child_pids] haritası (O(N), ek syscall yok!)
        children_map: dict[int, list[int]] = {}
        for os_pid, (os_ppid, _threads, _name) in all_os_procs.items():
            children_map.setdefault(os_ppid, []).append(os_pid)

        def count_descendants(root_pid: int) -> int:
            total = 0
            stack = list(children_map.get(root_pid, ()))
            seen = {root_pid}
            while stack:
                cid = stack.pop()
                if cid in seen:
                    continue
                seen.add(cid)
                total += 1
                stack.extend(children_map.get(cid, ()))
            return total

        raw_entries: list[dict[str, Any]] = []
        active_keys: set[tuple[int, float]] = set()
        current_names: dict[tuple[int, float], str] = {}
        events: list[LifecycleEvent] = []

        vm = psutil.virtual_memory()
        sys_ram_total = max(1, int(vm.total))

        # 1. Aşama: Sadece Python süreçleri için psutil metriklerini oku
        for pid, (ppid, num_threads, name) in all_os_procs.items():
            if pid in self._own_pids or not is_python_process_name(name):
                continue

            try:
                temp_proc = psutil.Process(pid)
                ctime = float(temp_proc.create_time())
                key = (pid, ctime)
                active_keys.add(key)

                with self._lock:
                    cached = self._proc_cache.get(key)
                    if cached is None:
                        cached = temp_proc
                        self._proc_cache[key] = cached
                        try:
                            cached.cpu_percent(interval=None)
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            pass
                    meta = self._meta_cache.get(key)

                # Değişmez meta verileri (cmdline, exe, cwd, venv) yalnızca 1 kez oku!
                if meta is None:
                    access_denied = False
                    try:
                        cmdline = cached.cmdline() or []
                    except psutil.AccessDenied:
                        cmdline = []
                        access_denied = True

                    try:
                        cwd = cached.cwd() or ""
                    except (psutil.AccessDenied, OSError):
                        cwd = ""

                    try:
                        exe = cached.exe() or ""
                    except (psutil.AccessDenied, OSError):
                        exe = cmdline[0] if cmdline else ""

                    display_name, category, script_path = parse_python_command(cmdline, cwd, name)
                    if access_denied and not cmdline:
                        display_name = f"{name}{tr(' (Admin)', ' (Yönetici)')}"

                    env_label = detect_python_env(exe, cmdline[0] if cmdline else "")
                    is_windowless = "pythonw" in name.lower() or "pyw" in name.lower()

                    if script_path:
                        folder_label = shorten_path(str(Path(script_path).parent))
                    elif cwd:
                        folder_label = shorten_path(cwd)
                    elif cmdline:
                        folder_label = "—"
                    else:
                        folder_label = tr("Access restricted", "Erişim kısıtlı") if access_denied else "-"

                    meta = {
                        "name": name,
                        "display_name": display_name,
                        "category": category,
                        "script_path": script_path,
                        "folder_label": folder_label,
                        "cmdline": tuple(cmdline),
                        "cmdline_str": " ".join(cmdline) if cmdline else name,
                        "cwd": cwd,
                        "exe": exe,
                        "env_label": env_label,
                        "is_windowless": is_windowless,
                        "access_denied": access_denied,
                    }
                    with self._lock:
                        self._meta_cache[key] = meta

                # Dinamik hızlı metrikler (oneshot içinde ~0.02ms/süreç!)
                with cached.oneshot():
                    try:
                        mem = cached.memory_info()
                        ram_bytes = int(mem.rss)
                        ram_private = int(getattr(mem, "private", mem.vms))
                    except (psutil.AccessDenied, OSError):
                        ram_bytes = 0
                        ram_private = 0

                    try:
                        raw_cpu = float(cached.cpu_percent(interval=None))
                        cpu_pct = min(100.0, raw_cpu / self._logical_cpus)
                    except (psutil.AccessDenied, OSError):
                        cpu_pct = 0.0

                    try:
                        handles = int(cached.num_handles()) if hasattr(cached, "num_handles") else 0
                    except (psutil.AccessDenied, OSError):
                        handles = 0

                    try:
                        prio_val = int(cached.nice())
                    except (psutil.AccessDenied, OSError):
                        prio_val = None

                # Durum: Windows'ta status() her süreç için ağır olduğundan,
                # yalnızca duraklatılmış bilinen veya seçili süreçte doğrulama yap
                status = "running"
                if pid in self._suspended_pids or pid == inspect_pid or not IS_WINDOWS:
                    try:
                        status = cached.status()
                        if status == psutil.STATUS_STOPPED:
                            self._suspended_pids.add(pid)
                        else:
                            self._suspended_pids.discard(pid)
                    except (psutil.AccessDenied, OSError):
                        status = "stopped" if pid in self._suspended_pids else "running"

                ram_pct = round((ram_bytes / sys_ram_total) * 100.0, 2)
                if status == "stopped":
                    status_label = tr("Paused", "Duraklatıldı")
                elif meta["is_windowless"] and status == "running":
                    status_label = tr("Silent", "Sessiz")
                else:
                    status_label = STATUS_TR.get(status, status.capitalize())

                raw_entries.append(
                    {
                        "pid": pid,
                        "ppid": ppid,
                        "create_time": ctime,
                        "status": status,
                        "status_label": status_label,
                        "cpu_percent": round(cpu_pct, 1),
                        "ram_bytes": ram_bytes,
                        "ram_private_bytes": ram_private,
                        "ram_percent": ram_pct,
                        "uptime_seconds": max(0.0, now - ctime) if ctime > 0 else 0.0,
                        "num_threads": num_threads,
                        "num_handles": handles,
                        "priority_value": prio_val,
                        "priority_label": PRIORITY_LABELS.get(prio_val, str(prio_val))
                        if prio_val is not None
                        else "-",
                        "children_count": count_descendants(pid),
                        **meta,
                    }
                )
                current_names[key] = meta["display_name"]
            except (psutil.NoSuchProcess, psutil.ZombieProcess):
                continue
            except Exception:
                continue

        # 2. Aşama: Windows py.exe / venv shim başlatıcı ebeveynlerini tespit et
        by_ppid: dict[int, list[dict[str, Any]]] = {}
        for item in raw_entries:
            by_ppid.setdefault(item["ppid"], []).append(item)

        records: list[ProcessRecord] = []
        for item in raw_entries:
            pid = item["pid"]
            children_py = by_ppid.get(pid, [])
            is_stub = False
            if children_py:
                low_name = item["name"].lower()
                if low_name in ("py.exe", "pyw.exe"):
                    is_stub = True
                elif item["ram_bytes"] < 15 * 1024 * 1024:
                    for ch in children_py:
                        if (
                            ch["display_name"] == item["display_name"]
                            and ch["script_path"] == item["script_path"]
                        ):
                            is_stub = True
                            break

            records.append(ProcessRecord(is_launcher_stub=is_stub, **item))

        records = self.resources.aggregate(records, all_os_procs, self._own_pids)
        # 3. Aşama: Önbellek temizliği & yaşam döngüsü olayları
        ts_str = datetime.now().strftime("%H:%M:%S")
        with self._lock:
            for k in [k for k in self._proc_cache if k not in active_keys]:
                self._proc_cache.pop(k, None)
                self._meta_cache.pop(k, None)

            if self._initialized:
                for k, label in current_names.items():
                    if k not in self._prev_known:
                        events.append(
                            LifecycleEvent(
                                timestamp=ts_str,
                                kind="start",
                                message=f"{tr('Process started: ', 'Yeni süreç başladı: ')}{label} (PID {k[0]})",
                            )
                        )
                for k, label in self._prev_known.items():
                    if k not in current_names:
                        events.append(
                            LifecycleEvent(
                                timestamp=ts_str,
                                kind="exit",
                                message=f"{tr('Process exited: ', 'Süreç sonlandı: ')}{label} (PID {k[0]})",
                            )
                        )
            self._prev_known = current_names
            self._initialized = True

            active_pids = {r.pid for r in records}
            self._suspended_pids.intersection_update(active_pids)
            for dead_pid in [p for p in self.pid_history if p not in active_pids]:
                self.pid_history.pop(dead_pid, None)
            for r in records:
                hist = self.pid_history.get(r.pid)
                if hist is None:
                    hist = deque(maxlen=42)
                    self.pid_history[r.pid] = hist
                hist.append((r.tree_cpu, r.tree_ram / (1024 * 1024)))

        counted = [r for r in records if not r.is_launcher_stub]
        total_ram = sum(r.tree_ram for r in counted)
        total_cpu = min(100.0, sum(r.tree_cpu for r in counted))

        with self._lock:
            self.global_cpu_history.append(total_cpu)
            self.global_ram_history.append(total_ram / (1024 * 1024))

        try:
            sys_cpu = float(psutil.cpu_percent(interval=None))
        except Exception:
            sys_cpu = 0.0

        # 4. Aşama: Seçili süreç için zengin detaylar (snapshot ağacından hızlı!)
        detail = None
        if inspect_pid is not None and any(r.pid == inspect_pid for r in records):
            detail = self._collect_detail(inspect_pid, all_os_procs, children_map, network)

        return ScanSnapshot(
            timestamp=now,
            records=tuple(records),
            total_ram_bytes=total_ram,
            system_ram_used=int(vm.used),
            system_ram_total=sys_ram_total,
            system_ram_percent=float(vm.percent),
            total_cpu_percent=round(total_cpu, 1),
            system_cpu_percent=round(sys_cpu, 1),
            logical_cpus=self._logical_cpus,
            detail=detail,
            events=tuple(events),
        )

    def _collect_detail(
        self,
        pid: int,
        all_os_procs: dict[int, tuple[int, int, str]],
        children_map: dict[int, list[int]],
        network: bool,
    ) -> Optional[ProcessDetail]:
        try:
            proc = psutil.Process(pid)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return None

        # Üst süreç adı (snapshot haritasından O(1))
        parent_name = "-"
        self_info = all_os_procs.get(pid)
        if self_info:
            ppid = self_info[0]
            p_info = all_os_procs.get(ppid)
            if p_info:
                parent_name = f"{p_info[2]} (PID {ppid})"
            elif ppid:
                parent_name = f"PID {ppid}"

        io_read = 0
        io_write = 0
        try:
            io = proc.io_counters()
            io_read = int(io.read_bytes)
            io_write = int(io.write_bytes)
        except (psutil.AccessDenied, psutil.NoSuchProcess, AttributeError, OSError):
            pass

        if not network:
            return ProcessDetail(
                pid=pid,
                parent_name=parent_name,
                io_read_bytes=io_read,
                io_write_bytes=io_write,
                children=(),
                connections=(),
                network=False,
            )

        # Alt süreçler (snapshot ağacından doğrudan topla)
        desc_pids: list[int] = []
        stack = list(children_map.get(pid, ()))
        seen = {pid}
        while stack:
            cid = stack.pop()
            if cid in seen:
                continue
            seen.add(cid)
            desc_pids.append(cid)
            stack.extend(children_map.get(cid, ()))

        children_list: list[dict[str, Any]] = []
        for cid in desc_pids[:40]:
            try:
                ch = psutil.Process(cid)
                ch_mem = ch.memory_info().rss
                ch_name = all_os_procs[cid][2] if cid in all_os_procs else ch.name()
                children_list.append(
                    {
                        "pid": cid,
                        "name": ch_name,
                        "ram": format_bytes(ch_mem),
                        "status": tr("Running", "Çalışıyor"),
                    }
                )
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue

        # Ağ bağlantıları
        conn_list: list[dict[str, Any]] = []
        try:
            conn_fn = getattr(proc, "net_connections", None) or proc.connections
            for c in conn_fn(kind="inet")[:40]:
                laddr = f"{c.laddr.ip}:{c.laddr.port}" if c.laddr else "-"
                raddr = f"{c.raddr.ip}:{c.raddr.port}" if c.raddr else "*"
                proto = "TCP" if c.type == 1 else "UDP"
                conn_list.append(
                    {
                        "proto": proto,
                        "local": laddr,
                        "remote": raddr,
                        "status": c.status or "-",
                    }
                )
        except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
            pass

        return ProcessDetail(
            pid=pid,
            parent_name=parent_name,
            io_read_bytes=io_read,
            io_write_bytes=io_write,
            children=tuple(children_list),
            connections=tuple(conn_list),
        )

    # -------------------------------------------------------------------------
    # SÜREÇ YÖNETİM İŞLEMLERİ
    # -------------------------------------------------------------------------

    def network_detail(self, pid, birth):
        """Potentially slow network queries run independently of the process sampler."""
        try:
            if abs(psutil.Process(pid).create_time() - birth) > 0.001:
                return None
            snapshot = _snapshot_all_processes()
            children = {}
            for child, (parent, _, _) in snapshot.items():
                children.setdefault(parent, []).append(child)
            detail = self._collect_detail(pid, snapshot, children, True)
            return detail if abs(psutil.Process(pid).create_time() - birth) <= 0.001 else None
        except (psutil.Error, OSError):
            return None

    def terminate_processes(
        self, pids: list[int], *, force: bool = False, kill_tree: bool = False, expected=None
    ) -> tuple[int, list[str]]:
        """Bir veya daha fazla süreci (ve istenirse alt süreçlerini) güvenle sonlandırır."""
        targets: list[psutil.Process] = []
        errors: list[str] = []

        for pid in pids:
            try:
                root_p = psutil.Process(pid)
                if expected is not None and abs(root_p.create_time() - expected.get(pid, -1)) > 0.001:
                    errors.append(
                        f"PID {pid}{tr(' changed. Action canceled.', ' değişti. İşlem iptal edildi.')}"
                    )
                    continue
                if kill_tree:
                    try:
                        targets.extend(root_p.children(recursive=True))
                    except (psutil.AccessDenied, psutil.NoSuchProcess):
                        pass
                targets.append(root_p)
            except psutil.NoSuchProcess:
                continue
            except psutil.AccessDenied:
                errors.append(
                    f"PID {pid}{tr(': Access denied (administrator rights may be required).', ': Erişim reddedildi (Yönetici izni gerekebilir).')}"
                )

        # Tekilleştir
        unique: dict[int, psutil.Process] = {p.pid: p for p in targets if p.pid not in self._own_pids}
        procs = list(unique.values())
        if not procs:
            return (0, errors)

        for p in procs:
            try:
                if force:
                    p.kill()
                else:
                    p.terminate()
            except psutil.NoSuchProcess:
                pass
            except psutil.AccessDenied:
                errors.append(
                    f"PID {p.pid}{tr(': Could not close (access denied).', ': Kapatılamadı (Erişim reddedildi).')}"
                )
            except Exception as exc:
                errors.append(f"PID {p.pid}: {exc}")

        gone, alive = psutil.wait_procs(procs, timeout=1.0 if force else 2.5)
        for p in alive:
            try:
                p.kill()
            except psutil.NoSuchProcess:
                pass
            except psutil.AccessDenied:
                errors.append(
                    f"PID {p.pid}{tr(': Could not force quit (access denied).', ': Zorla sonlandırılamadı (Erişim reddedildi).')}"
                )
            except Exception as exc:
                errors.append(f"PID {p.pid}: {exc}")

        if alive:
            gone2, still_alive = psutil.wait_procs(alive, timeout=1.2)
            gone.extend(gone2)
            for p in still_alive:
                errors.append(f"PID {p.pid}{tr(': Process not responding.', ': Süreç yanıt vermiyor.')}")

        return (len(gone), errors)

    def restart_process(self, record: ProcessRecord) -> tuple[bool, str]:
        """Seçili süreci kapatıp aynı komut, ortam ve çalışma diziniyle yeniden başlatır."""
        if not record.cmdline:
            return (
                False,
                f"PID {record.pid}{tr(' command line unavailable. Cannot restart.', ' için komut satırı okunamadı; yeniden başlatılamıyor.')}",
            )

        cmd = list(record.cmdline)
        cwd = record.cwd if (record.cwd and os.path.isdir(record.cwd)) else None
        if cwd is None and record.script_path:
            parent_dir = str(Path(record.script_path).parent)
            if os.path.isdir(parent_dir):
                cwd = parent_dir

        if record.script_path and GATE.duplicate(record.script_path, exclude=record.pid):
            return False, tr(
                "Script already running. Restart canceled.",
                "Aynı betik zaten çalışıyor. Yeniden başlatma iptal edildi.",
            )
        gone, errors = self.terminate_processes(
            [record.pid], force=False, kill_tree=True, expected={record.pid: record.create_time}
        )
        if not gone and not errors:
            return False, tr("Process already exited.", "Süreç zaten sona ermiş.")
        if errors:
            return (
                False,
                tr("Could not stop the old process: ", "Eski süreç durdurulamadı: ") + "; ".join(errors),
            )

        try:
            creationflags = 0
            if IS_WINDOWS:
                if record.is_windowless:
                    creationflags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
                else:
                    creationflags = subprocess.CREATE_NEW_CONSOLE | subprocess.CREATE_NEW_PROCESS_GROUP

            def launch():
                return spawn_external(cmd, cwd=cwd, creationflags=creationflags)

            new_proc = GATE.launch(record.script_path, launch) if record.script_path else launch()
            return (
                True,
                f"""'{record.display_name}{tr("' restarted (new PID: ", "' yeniden başlatıldı (Yeni PID: ")}{new_proc.pid}).""",
            )
        except Exception as exc:
            return (False, f"{tr('Restart failed: ', 'Yeniden başlatma başarısız: ')}{exc}")

    def toggle_suspend(self, pid: int, expected=None) -> tuple[bool, str]:
        """Süreci duraklatır (suspend) veya devam ettirir (resume)."""
        try:
            p = psutil.Process(pid)
            if expected is not None and abs(p.create_time() - expected) > 0.001:
                return False, tr("Process identity changed.", "Süreç kimliği değişti.")
            if p.status() == psutil.STATUS_STOPPED:
                p.resume()
                self._suspended_pids.discard(pid)
                return (True, f"PID {pid}{tr(' resumed.', ' devam ettirildi.')}")
            p.suspend()
            self._suspended_pids.add(pid)
            return (True, f"PID {pid}{tr(' paused.', ' duraklatıldı.')}")
        except psutil.NoSuchProcess:
            self._suspended_pids.discard(pid)
            return (False, f"PID {pid}{tr(' is no longer running.', ' artık çalışmıyor.')}")
        except psutil.AccessDenied:
            return (
                False,
                f"PID {pid}{tr(': Access denied (administrator rights required).', ': Erişim reddedildi (Yönetici izni gerekir).')}",
            )
        except Exception as exc:
            return (False, f"{tr('Action failed: ', 'İşlem başarısız: ')}{exc}")

    def set_priority(self, pid: int, priority_class: int, expected=None) -> tuple[bool, str]:
        """Windows süreç önceliğini değiştirir."""
        try:
            p = psutil.Process(pid)
            if expected is not None and abs(p.create_time() - expected) > 0.001:
                return False, tr("Process identity changed.", "Süreç kimliği değişti.")
            p.nice(priority_class)
            label = PRIORITY_LABELS.get(priority_class, str(priority_class))
            return (
                True,
                f"""PID {pid}{tr(" priority set to '", " önceliği '")}{label}{tr("'.", "' olarak ayarlandı.")}""",
            )
        except psutil.NoSuchProcess:
            return (False, f"PID {pid}{tr(' is no longer running.', ' artık çalışmıyor.')}")
        except psutil.AccessDenied:
            return (
                False,
                f"PID {pid}{tr(': Unable to change priority (access denied).', ': Öncelik değiştirilemedi (Erişim reddedildi).')}",
            )
        except Exception as exc:
            return (False, f"{tr('Priority error: ', 'Öncelik hatası: ')}{exc}")

    def launch_script(
        self,
        script_path: str,
        args_str: str = "",
        cwd: str = "",
        *,
        background: bool = False,
        python_exe: str = "",
    ) -> tuple[bool, str]:
        """Yeni bir Python betiği/botu başlatır."""
        if not script_path or not os.path.isfile(script_path):
            return (
                False,
                tr(
                    "Select a valid Python script (.py / .pyw).",
                    "Geçerli bir Python (.py / .pyw) dosyası seçilmedi.",
                ),
            )

        exe = (
            python_exe.strip()
            if python_exe and os.path.isfile(python_exe)
            else find_project_python(script_path, windowless=background)
        )
        if not exe or not os.path.isfile(exe) or is_reader(exe):
            return False, tr(
                "Python not found. Choose python.exe in the launch dialog.",
                "Python bulunamadı. Bot başlat penceresinden python.exe seçin.",
            )
        work_dir = cwd.strip() if (cwd and os.path.isdir(cwd.strip())) else str(Path(script_path).parent)

        try:
            extra_args = shlex.split(args_str, posix=False) if args_str.strip() else []
            # Windows shlex.split tırnakları bırakabilir; dıştaki tırnakları temizle
            extra_args = [
                a[1:-1] if len(a) >= 2 and a[0] == a[-1] and a[0] in ('"', "'") else a for a in extra_args
            ]
        except ValueError as exc:
            return (False, f"{tr('Argument syntax error: ', 'Argüman sözdizimi hatası: ')}{exc}")

        cmd = [exe, script_path, *extra_args]
        try:
            creationflags = 0
            if IS_WINDOWS:
                if background or script_path.lower().endswith(".pyw"):
                    creationflags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
                else:
                    creationflags = subprocess.CREATE_NEW_CONSOLE | subprocess.CREATE_NEW_PROCESS_GROUP
            proc = GATE.launch(
                script_path, lambda: spawn_external(cmd, cwd=work_dir, creationflags=creationflags)
            )
            return (
                True,
                f"""'{os.path.basename(script_path)}{tr("' started (PID: ", "' başlatıldı (PID: ")}{proc.pid}).""",
            )
        except Exception as exc:
            return (False, f"{tr('Script launch failed: ', 'Betik başlatılamadı: ')}{exc}")

    @staticmethod
    def open_location(script_path: str, cwd: str) -> tuple[bool, str]:
        """Betik dosyasını Explorer'da seçili olarak açar veya çalışma klasörünü gösterir."""
        try:
            if IS_WINDOWS:
                if script_path and os.path.isfile(script_path):
                    spawn_external(["explorer", "/select,", os.path.normpath(script_path)])
                    return (
                        True,
                        f"{tr('Opened location: ', 'Konum açıldı: ')}{os.path.basename(script_path)}",
                    )
                if cwd and os.path.isdir(cwd):
                    os.startfile(os.path.normpath(cwd))
                    return (True, f"{tr('Opened folder: ', 'Klasör açıldı: ')}{cwd}")
                return (
                    False,
                    tr(
                        "No accessible path for this process.",
                        "Bu süreç için erişilebilir bir dosya/klasör yolu bulunamadı.",
                    ),
                )
            target = str(Path(script_path).parent) if script_path else cwd
            if target and os.path.isdir(target):
                subprocess.Popen(["xdg-open", target])
                return (True, f"{tr('Opened folder: ', 'Klasör açıldı: ')}{target}")
            return (False, tr("Location not found.", "Konum bulunamadı."))
        except Exception as exc:
            return (False, f"{tr('Could not open location: ', 'Konum açılamadı: ')}{exc}")


# =============================================================================
# ÖZEL HAFİF CANLI GRAFİK BİLEŞENİ (SparklineCanvas)
# =============================================================================


class SparklineCanvas(tk.Canvas):
    """Sıfır ek bağımlılıkla pürüzsüz gerçek zamanlı CPU / RAM sparkline grafiği."""

    def __init__(
        self,
        master: tk.Misc,
        *,
        height: int = 58,
        bg: str = THEME["bg_panel"],
        line_primary: str = THEME["teal"],
        fill_primary: str = "#19535f",
        line_secondary: Optional[str] = THEME["lavender"],
        **kwargs: Any,
    ) -> None:
        super().__init__(
            master,
            height=round(height * master.winfo_toplevel()._get_window_scaling()),
            bg=bg,
            highlightthickness=0,
            bd=0,
            **kwargs,
        )
        self._line_primary = line_primary
        self._fill_primary = fill_primary
        self._line_secondary = line_secondary
        self._series1: list[float] = []
        self._series2: list[float] = []
        self._label1 = ""
        self._label2 = ""
        self._max1: Optional[float] = None
        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Map>", lambda _e: self._redraw())

    def update_data(
        self,
        series1: list[float],
        series2: Optional[list[float]] = None,
        *,
        label1: str = "",
        label2: str = "",
        fixed_max1: Optional[float] = None,
    ) -> None:
        self._series1 = list(series1)
        self._series2 = list(series2) if series2 is not None else []
        self._label1 = label1
        self._label2 = label2
        self._max1 = fixed_max1
        if self.winfo_viewable():
            self._redraw()

    def _redraw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 40 or h < 30:
            return
        scale = self.winfo_toplevel()._get_window_scaling()
        top = round(17 * scale)
        pad = round(4 * scale)
        mw = w - 2 * pad
        mh = max(1, h - top - pad)
        s = 2
        im = Image.new("RGB", (w * s, h * s), self.cget("bg"))
        pen = ImageDraw.Draw(im)
        for frac in (0, 0.5, 1):
            y = int((top + mh * frac) * s)
            for x in range(pad * s, (w - pad) * s, 6 * s):
                pen.line((x, y, x + 2 * s, y), width=s, fill=THEME["border"])

        def draw(values, peak, color, area=None):
            if len(values) < 2 or not color:
                return
            ymax = max(1, peak or max(values) * 1.13)
            pts = [
                (
                    round((pad + mw * i / (len(values) - 1)) * s),
                    round((top + (1 - min(1, max(0, value / ymax))) * mh) * s),
                )
                for i, value in enumerate(values)
            ]
            if area:
                mask = Image.new("L", im.size)
                ImageDraw.Draw(mask).polygon([(pad * s, h * s), *pts, ((w - pad) * s, h * s)], fill=255)
                fade = (
                    Image.linear_gradient("L").transpose(Image.Transpose.FLIP_TOP_BOTTOM).resize(im.size)
                )
                mask.paste(fade, mask=mask)
                im.paste(area, (0, 0, *im.size), mask)
            pen.line(pts, fill=color, width=round(1.65 * s * scale), joint="curve")
            x, y = pts[-1]
            r = round(2.65 * scale * s)
            pen.ellipse((x - r, y - r, x + r, y + r), fill=color)

        draw(self._series1, self._max1, self._line_primary, self._fill_primary)
        draw(self._series2, None, self._line_secondary)
        self.trace = ImageTk.PhotoImage(im.resize((w, h), Image.Resampling.BILINEAR), master=self)
        self.create_image(0, 0, image=self.trace, anchor="nw")
        font = ("Segoe UI", -round(10 * scale), "bold")
        self.create_text(
            pad, round(6 * scale), text=self._label1, fill=self._line_primary, anchor="w", font=font
        )
        if self._line_secondary:
            self.create_text(
                w - pad,
                round(6 * scale),
                text=self._label2,
                fill=self._line_secondary,
                anchor="e",
                font=font,
            )


# =============================================================================
# ÖZEL KOYU TEMA MODALLAR (Onay & Yeni Bot Başlat)
# =============================================================================


class ConfirmDialog(ctk.CTkToplevel):
    """Koyu temalı, süreç önizlemeli ve alt-süreç seçenekli modern onay penceresi."""

    def __init__(
        self,
        parent: ctk.CTk,
        *,
        title: str,
        message: str,
        items: list[str],
        confirm_text: str = tr("Confirm", "Onayla"),
        danger: bool = True,
        show_tree_option: bool = False,
        default_tree: bool = False,
    ) -> None:
        super().__init__(parent)
        self.iconbitmap(str(ART / "PyReader.ico"))
        self.title(title)
        self.configure(fg_color=THEME["bg_app"])
        self.resizable(False, False)
        self.confirmed = False
        self.kill_tree_var = tk.BooleanVar(value=default_tree)

        card = ctk.CTkFrame(
            self,
            fg_color=THEME["bg_panel"],
            border_width=1,
            border_color=THEME["border"],
            corner_radius=12,
        )
        card.pack(fill="both", expand=True, padx=16, pady=16)

        accent = THEME["red"] if danger else THEME["blue"]
        ctk.CTkLabel(
            card,
            text=title,
            font=ctk.CTkFont("Segoe UI", 15, "bold"),
            text_color=accent,
            anchor="w",
        ).pack(fill="x", padx=18, pady=(16, 4))

        ctk.CTkLabel(
            card,
            text=message,
            font=ctk.CTkFont("Segoe UI", 12),
            text_color=THEME["text"],
            anchor="w",
            justify="left",
            wraplength=420,
        ).pack(fill="x", padx=18, pady=(0, 10))

        if items:
            list_box = ctk.CTkTextbox(
                card,
                height=min(150, max(54, 24 * len(items) + 12)),
                fg_color=THEME["bg_surface"],
                border_width=1,
                border_color=THEME["border"],
                text_color=THEME["text_dim"],
                font=ctk.CTkFont("Consolas", 11),
                corner_radius=8,
            )
            list_box.pack(fill="x", padx=18, pady=(0, 10))
            list_box.insert("1.0", "\n".join(f"• {line}" for line in items))
            list_box.configure(state="disabled")

        if show_tree_option:
            ctk.CTkCheckBox(
                card,
                text=tr(
                    "Also stop child processes (browsers, workers, etc.)",
                    "Alt süreçleri de sonlandır (Tarayıcı, worker vb.)",
                ),
                variable=self.kill_tree_var,
                font=ctk.CTkFont("Segoe UI", 12),
                text_color=THEME["text_dim"],
                fg_color=THEME["red"] if danger else THEME["blue"],
                hover_color=THEME["red_hover"] if danger else THEME["blue_hover"],
                border_color=THEME["border_strong"],
                checkbox_width=18,
                checkbox_height=18,
            ).pack(anchor="w", padx=18, pady=(0, 12))

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.pack(fill="x", padx=18, pady=(4, 16))

        ctk.CTkButton(
            btn_row,
            text=tr("Cancel", "Vazgeç"),
            width=100,
            height=34,
            fg_color=THEME["bg_elevated"],
            hover_color=THEME["bg_hover"],
            text_color=THEME["text"],
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            command=self._cancel,
        ).pack(side="right")

        ctk.CTkButton(
            btn_row,
            text=confirm_text,
            width=130,
            height=34,
            fg_color=THEME["red"] if danger else THEME["blue"],
            hover_color=THEME["red_hover"] if danger else THEME["blue_hover"],
            text_color=THEME["dark_ink"],
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            command=self._confirm,
        ).pack(side="right", padx=(0, 10))

        self.bind("<Escape>", lambda _e: self._cancel())
        self.bind("<Return>", lambda _e: self._confirm())
        self._center_on_parent(parent, 490)
        self.transient(parent)
        self.lift()
        self.focus_force()
        self.after(30, self._safe_grab)

    def _safe_grab(self) -> None:
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def _center_on_parent(self, parent: ctk.CTk, width: int) -> None:
        self.update_idletasks()
        scale = self._get_window_scaling()
        h = int(self.winfo_reqheight() / scale) + 2
        px = int(parent.winfo_rootx() + (parent.winfo_width() - width * scale) / 2)
        py = int(parent.winfo_rooty() + (parent.winfo_height() - h * scale) / 2)
        self.geometry(f"{width}x{h}+{max(0, px)}+{max(35, py)}")

    def _confirm(self) -> None:
        self.confirmed = True
        self.destroy()

    def _cancel(self) -> None:
        self.confirmed = False
        self.destroy()


class LaunchBotDialog(ctk.CTkToplevel):
    """Yeni Python botu / betiği başlatma penceresi (otomatik .venv algılama destekli)."""

    def __init__(
        self,
        parent: ctk.CTk,
        recent_scripts: list[dict[str, Any]],
        on_launch: Callable[[str, str, str, bool, str], None],
    ) -> None:
        super().__init__(parent)
        self.iconbitmap(str(ART / "PyReader.ico"))
        self.title(tr("Launch Python bot", "Yeni Python Botu Başlat"))
        self.configure(fg_color=THEME["bg_app"])
        self.resizable(False, False)
        self._on_launch = on_launch

        card = ctk.CTkFrame(
            self,
            fg_color=THEME["bg_panel"],
            border_width=1,
            border_color=THEME["border"],
            corner_radius=12,
        )
        card.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(
            card,
            text=tr("Launch a Python script or bot", "Yeni Python Betiği / Botu Başlat"),
            font=ctk.CTkFont("Segoe UI", 16, "bold"),
            text_color=THEME["blue"],
            anchor="w",
        ).pack(fill="x", padx=20, pady=(16, 4))

        ctk.CTkLabel(
            card,
            text=tr(
                "Select a .py / .pyw file. A project .venv is detected automatically.",
                "Bir .py / .pyw dosyası seçin. Proje klasöründe .venv varsa otomatik algılanır.",
            ),
            font=ctk.CTkFont("Segoe UI", 11),
            text_color=THEME["text_dim"],
            anchor="w",
        ).pack(fill="x", padx=20, pady=(0, 12))

        # Son çalıştırılanlar
        if recent_scripts:
            rec_frame = ctk.CTkFrame(card, fg_color="transparent")
            rec_frame.pack(fill="x", padx=20, pady=(0, 10))
            ctk.CTkLabel(
                rec_frame,
                text=tr("Recent scripts", "Son Başlatılanlar:"),
                font=ctk.CTkFont("Segoe UI", 11, "bold"),
                text_color=THEME["text_dim"],
            ).pack(anchor="w", pady=(0, 4))

            recent_map = {
                f"{os.path.basename(r['path'])}  —  {r['path']}": r
                for r in recent_scripts
                if r.get("path")
            }
            if recent_map:
                self._recent_map = recent_map
                combo = ctk.CTkOptionMenu(
                    rec_frame,
                    values=[tr("Quick selection...", "Hızlı seçim yapın..."), *recent_map.keys()],
                    fg_color=THEME["bg_surface"],
                    button_color=THEME["bg_elevated"],
                    button_hover_color=THEME["bg_hover"],
                    text_color=THEME["text"],
                    dropdown_fg_color=THEME["bg_panel"],
                    dropdown_hover_color=THEME["bg_selected"],
                    command=self._apply_recent,
                )
                combo.set(tr("Quick selection...", "Hızlı seçim yapın..."))
                combo.pack(fill="x")

        # Betik yolu
        self.script_var = tk.StringVar()
        self.args_var = tk.StringVar()
        self.cwd_var = tk.StringVar()
        self.py_var = tk.StringVar(value="")
        self.bg_var = tk.BooleanVar(value=False)

        self._add_path_field(
            card,
            tr("Script file (.py / .pyw)", "Betik Dosyası (.py / .pyw):"),
            self.script_var,
            self._browse_script,
        )
        self._add_entry_field(
            card,
            tr("Command line arguments (optional)", "Komut Satırı Argümanları (isteğe bağlı):"),
            self.args_var,
            placeholder="--port 8080 --debug",
        )
        self._add_path_field(
            card, tr("Working directory (CWD)", "Çalışma Dizini (CWD):"), self.cwd_var, self._browse_cwd
        )
        self._add_path_field(
            card,
            tr(
                "Python interpreter (auto-detect venv)", "Python Yorumlayıcısı (venv otomatik algılanır):"
            ),
            self.py_var,
            self._browse_python,
        )

        # Çalışma modu
        mode_row = ctk.CTkFrame(card, fg_color=THEME["bg_surface"], corner_radius=8)
        mode_row.pack(fill="x", padx=20, pady=(6, 14))
        ctk.CTkCheckBox(
            mode_row,
            text=tr(
                "Run without a console window (pythonw)",
                "Arka planda sessiz çalıştır (konsol penceresi açma / pythonw)",
            ),
            variable=self.bg_var,
            command=self._sync_python_mode,
            font=ctk.CTkFont("Segoe UI", 12),
            text_color=THEME["text"],
            fg_color=THEME["blue"],
            hover_color=THEME["blue_hover"],
            border_color=THEME["border_strong"],
            checkbox_width=18,
            checkbox_height=18,
        ).pack(anchor="w", padx=12, pady=10)

        # Alt butonlar
        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(fill="x", padx=20, pady=(2, 18))

        ctk.CTkButton(
            btns,
            text=tr("Cancel", "İptal"),
            width=100,
            height=36,
            fg_color=THEME["bg_elevated"],
            hover_color=THEME["bg_hover"],
            text_color=THEME["text"],
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            command=self.destroy,
        ).pack(side="right")

        ctk.CTkButton(
            btns,
            text=tr("▶ Start", "▶ Başlat"),
            width=140,
            height=36,
            fg_color=THEME["green"],
            hover_color=THEME["green_hover"],
            text_color=THEME["dark_ink"],
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            command=self._submit,
        ).pack(side="right", padx=(0, 10))

        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Return>", lambda _e: self._submit())
        self._center_on_parent(parent, 580)
        self.transient(parent)
        self.lift()
        self.focus_force()
        self.after(30, self._safe_grab)

    def _safe_grab(self) -> None:
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def _center_on_parent(self, parent: ctk.CTk, width: int) -> None:
        self.update_idletasks()
        scale = self._get_window_scaling()
        h = int(self.winfo_reqheight() / scale) + 2
        px = int(parent.winfo_rootx() + (parent.winfo_width() - width * scale) / 2)
        py = int(parent.winfo_rooty() + (parent.winfo_height() - h * scale) / 2)
        self.geometry(f"{width}x{h}+{max(0, px)}+{max(35, py)}")

    def _add_path_field(
        self,
        master: ctk.CTkFrame,
        label: str,
        var: tk.StringVar,
        browse_cmd: Callable[[], None],
    ) -> None:
        ctk.CTkLabel(
            master,
            text=label,
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            text_color=THEME["text_dim"],
            anchor="w",
        ).pack(fill="x", padx=20, pady=(4, 3))
        row = ctk.CTkFrame(master, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=(0, 6))
        ctk.CTkEntry(
            row,
            textvariable=var,
            height=34,
            fg_color=THEME["bg_surface"],
            border_color=THEME["border"],
            text_color=THEME["text"],
            font=ctk.CTkFont("Consolas", 11),
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(
            row,
            text=tr("Browse", "Gözat"),
            width=76,
            height=34,
            fg_color=THEME["bg_elevated"],
            hover_color=THEME["bg_hover"],
            text_color=THEME["text"],
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            command=browse_cmd,
        ).pack(side="right")

    def _add_entry_field(
        self,
        master: ctk.CTkFrame,
        label: str,
        var: tk.StringVar,
        placeholder: str = "",
    ) -> None:
        ctk.CTkLabel(
            master,
            text=label,
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            text_color=THEME["text_dim"],
            anchor="w",
        ).pack(fill="x", padx=20, pady=(4, 3))
        ctk.CTkEntry(
            master,
            textvariable=var,
            placeholder_text=placeholder,
            height=34,
            fg_color=THEME["bg_surface"],
            border_color=THEME["border"],
            text_color=THEME["text"],
            font=ctk.CTkFont("Consolas", 11),
        ).pack(fill="x", padx=20, pady=(0, 6))

    def _apply_recent(self, selection: str) -> None:
        item = getattr(self, "_recent_map", {}).get(selection)
        if not item:
            return
        self.script_var.set(item.get("path", ""))
        self.args_var.set("")
        self.cwd_var.set(item.get("cwd", ""))
        self.bg_var.set(bool(item.get("background", False)))
        self.py_var.set(item.get("python_exe") or "")

    def _browse_script(self) -> None:
        path = filedialog.askopenfilename(
            parent=self,
            title=tr("Select Python script", "Python Betiği Seç"),
            filetypes=[
                (tr("Python files", "Python Dosyaları"), "*.py *.pyw"),
                (tr("All files", "Tüm Dosyalar"), "*.*"),
            ],
        )
        if path:
            self.script_var.set(path)
            self.cwd_var.set(str(Path(path).parent))
            if path.lower().endswith(".pyw"):
                self.bg_var.set(True)
            self.py_var.set(find_project_python(path, windowless=self.bg_var.get()))

    def _browse_cwd(self) -> None:
        folder = filedialog.askdirectory(
            parent=self, title=tr("Select working directory", "Çalışma Klasörü Seç")
        )
        if folder:
            self.cwd_var.set(folder)

    def _browse_python(self) -> None:
        path = filedialog.askopenfilename(
            parent=self,
            title=tr("Select Python interpreter", "Python Yorumlayıcısı Seç"),
            filetypes=[
                (tr("Executable", "Çalıştırılabilir"), "*.exe"),
                (tr("All files", "Tüm Dosyalar"), "*.*"),
            ],
        )
        if path:
            self.py_var.set(path)

    def _sync_python_mode(self) -> None:
        script = self.script_var.get().strip()
        if script and os.path.isfile(script):
            selected = self.py_var.get().strip()
            if selected and Path(selected).is_file():
                current = Path(selected)
                if current.name.lower() in ("python.exe", "pythonw.exe"):
                    alt = current.with_name("pythonw.exe" if self.bg_var.get() else "python.exe")
                    if alt.is_file():
                        self.py_var.set(str(alt))
            else:
                self.py_var.set(find_project_python(script, windowless=self.bg_var.get()))

    def _submit(self) -> None:
        script = self.script_var.get().strip()
        if not script or not os.path.isfile(script) or Path(script).suffix.lower() not in (".py", ".pyw"):
            messagebox.showwarning(
                tr("Missing file", "Eksik Dosya"),
                tr("Select a valid .py or .pyw file.", "Lütfen geçerli bir .py veya .pyw dosyası seçin."),
                parent=self,
            )
            return
        exe = self.py_var.get().strip() or find_project_python(script, self.bg_var.get())
        if not exe or not os.path.isfile(exe) or is_reader(exe):
            messagebox.showwarning(
                tr("Python interpreter", "Python yorumlayıcısı"),
                tr(
                    "No Python installation found. Choose python.exe in the interpreter field.",
                    "Bir Python kurulumu bulunamadı. Yorumlayıcı alanından python.exe seçin.",
                ),
                parent=self,
            )
            return
        self._on_launch(
            str(Path(script).resolve()),
            self.args_var.get().strip(),
            self.cwd_var.get().strip(),
            self.bg_var.get(),
            exe,
        )
        self.destroy()


# =============================================================================
# ANA UYGULAMA (PyReaderApp)
# =============================================================================


class PyReaderApp(ctk.CTk):
    """Modern, gerçek zamanlı, asenkron taramalı Python Süreç & Bot Yöneticisi."""

    def __init__(self) -> None:
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        super().__init__()

        self.iconbitmap(str(ART / "PyReader.ico"))
        self.settings = AppSettings.load()
        # Tk object finalizers must run on the UI thread. Worker allocations
        # otherwise trigger cyclic collection of detached widgets and fonts.
        self._priority = interactive_priority()
        self._gc_enabled = gc.isenabled()
        if self._gc_enabled:
            gc.disable()
            self._collections = 0
            self.after(1100, self._collect_widgets)
        self.player = ModelPlayer(self)
        self.engine = ProcessEngine()
        self._executor = ThreadPoolExecutor(max_workers=3, thread_name_prefix="pyreader")
        self._result_queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.art = ART
        self.hub = None
        self._supervisor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="profiles")
        self.notices = deque(maxlen=120)
        self._busy_fleet = set()
        self._previous_status = {}
        self._detail_job = None
        self._recent_detail = None
        self._recent_detail_time = 0.0
        self._detail_birth = None
        self._group_options = []
        self.tray = Tray(self, ART / "PyReader.ico")
        self.fleet = Fleet(
            self.settings._config_path().parent,
            GATE,
            find_project_python,
            spawn_external,
            lambda kind, value: self._result_queue.put((kind, value)),
        )

        # Durum değişkenleri
        self._closing = False
        self._last_selection = None
        self._old_placeholder = None
        self._deferred_paint = False
        self.bind("<Map>", self._restore_view, add="+")
        self.bind("<Unmap>", self._hide_view, add="+")
        self._scan_in_flight = False
        self._scan_pending = False
        self._scan_timer_id: Optional[str] = None
        self._toast_timer_id: Optional[str] = None
        self._latest_snapshot: Optional[ScanSnapshot] = None
        self._records_by_pid: dict[int, ProcessRecord] = {}
        self._filtered_records: list[ProcessRecord] = []
        self._inspected_pid: Optional[int] = None
        self._event_log: deque[LifecycleEvent] = deque(maxlen=150)

        # Filtre ve sıralama
        self._sort_col = self.settings.sort_col
        self._sort_reverse = self.settings.sort_reverse
        self._search_query = ""
        self._category_filter = tr("All", "Tümü")
        self._auto_refresh_var = tk.BooleanVar(value=self.settings.auto_refresh)
        self._hide_launchers_var = tk.BooleanVar(value=self.settings.hide_launchers)
        self._inspector_visible = self.settings.show_inspector

        # Pencere yapılandırması
        self.title(f"{APP_NAME} — {APP_SUBTITLE}")
        self.configure(fg_color=THEME["bg_app"])
        self.minsize(980, 620)
        self._apply_saved_geometry()

        # Arayüzü oluştur
        self._build_layout()
        self._build_context_menu()
        self._bind_shortcuts()

        # Başlangıç logu
        self._push_event(
            "action",
            f"{APP_NAME} v{APP_VERSION}{tr(' started (cores: ', ' başlatıldı (Çekirdek: ')}{self.engine._logical_cpus}).",
        )

        # Kapanış yakalayıcı
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # Kuyruk tüketici & ilk tarama
        self.after(75, self.player.tick)
        self.after(60, self._poll_results)
        self.after(100, self._trigger_scan)
        self.after(450, self._fleet_tick)

    # -------------------------------------------------------------------------
    # PENCERE & STİL YAPILANDIRMASI
    # -------------------------------------------------------------------------

    def _apply_saved_geometry(self) -> None:
        scale = self._get_window_scaling()
        max_w = max(980, int((self.winfo_screenwidth() - 32) / scale))
        max_h = max(620, int((self.winfo_screenheight() - 104) / scale))
        match = re.fullmatch(r"(\d+)x(\d+)([+-]\d+)?([+-]\d+)?", self.settings.geometry)
        w, h = (int(match[1]), int(match[2])) if match else (1420, 850)
        w, h = min(w, max_w), min(h, max_h)
        x, y = (
            (self.winfo_screenwidth() - int(w * scale)) // 2,
            (self.winfo_screenheight() - int(h * scale)) // 2 - 18,
        )
        if match and match[3] and match[4]:
            a, b = int(match[3]), int(match[4])
            if (
                0 <= a <= self.winfo_screenwidth() - w * scale
                and 15 <= b <= self.winfo_screenheight() - h * scale - 35
            ):
                x, y = a, b
        self.geometry(f"{w}x{h}+{max(0, x)}+{max(20, y)}")

    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        self._build_header()  # Row 0
        self._build_kpi_strip()  # Row 1
        self._build_toolbar()  # Row 2
        self._build_main_workspace()  # Row 3
        self._build_bottom_bar()  # Row 4

    def _select_language(self, label):
        try:
            save_language(OPTIONS[label])
        except OSError as error:
            self.language_menu.set(next(k for k, v in OPTIONS.items() if v == read_language()))
            messagebox.showerror("PyReader", str(error), parent=self)
            return
        messagebox.showinfo(
            "PyReader",
            "Language saved. Reopen PyReader to apply it."
            if label == "English"
            else "Dil kaydedildi. Uygulamak için PyReader’ı kapatıp yeniden açın.",
            parent=self,
        )

    def _build_header(self):
        header = ctk.CTkFrame(self, fg_color=THEME["bg_app"], corner_radius=0)
        header.grid(row=0, column=0, sticky="ew", padx=18, pady=(13, 12))
        header.grid_columnconfigure(1, weight=1)
        brand = ctk.CTkFrame(header, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="w")
        logo = ctk.CTkImage(light_image=Image.open(ART / "logo.png"), size=(54, 54))
        ctk.CTkLabel(brand, text="", image=logo).pack(side="left", padx=(0, 10))
        column = ctk.CTkFrame(brand, fg_color="transparent")
        column.pack(side="left")
        top = ctk.CTkFrame(column, fg_color="transparent")
        top.pack(anchor="w")
        ctk.CTkLabel(
            top, text=APP_NAME, font=ctk.CTkFont("Segoe UI", 24, "bold"), text_color=THEME["text"]
        ).pack(side="left")
        live = self.settings.auto_refresh
        self.live_pill = ctk.CTkLabel(
            top,
            text=tr("●  LIVE", "●  CANLI") if live else tr("●  MANUAL", "●  MANUEL"),
            fg_color=THEME["green_dim"] if live else THEME["yellow_dim"],
            text_color=THEME["green"] if live else THEME["yellow"],
            height=21,
            padx=9,
            corner_radius=10,
            font=ctk.CTkFont("Segoe UI", 10, "bold"),
        )
        self.live_pill.pack(side="left", padx=(8, 0), pady=(4, 0))
        self.language_menu = ctk.CTkOptionMenu(
            top,
            values=list(OPTIONS),
            width=80,
            height=23,
            command=self._select_language,
            fg_color=THEME["bg_surface"],
            button_color=THEME["bg_surface"],
            button_hover_color=THEME["bg_hover"],
            text_color=THEME["text_dim"],
            dropdown_fg_color=THEME["bg_panel"],
            font=ctk.CTkFont("Segoe UI", 11),
        )
        self.language_menu.set(next(k for k, v in OPTIONS.items() if v == LANGUAGE))
        self.language_menu.pack(side="left", padx=(6, 0), pady=(4, 0))
        ctk.CTkLabel(
            column,
            text=tr("Python process and bot manager", "Python süreç ve bot yöneticisi"),
            height=19,
            font=ctk.CTkFont("Segoe UI", 12),
            text_color=THEME["text_muted"],
        ).pack(anchor="w")
        controls = ctk.CTkFrame(header, fg_color="transparent")
        controls.grid(row=0, column=1, sticky="e")
        self.motion_var = tk.BooleanVar(value=self.settings.animation)

        def switch(text, variable, cmd):
            sw = ctk.CTkSwitch(
                controls,
                text=text,
                variable=variable,
                command=cmd,
                width=92,
                switch_width=35,
                switch_height=19,
                button_length=0,
                progress_color=THEME["blue_active"],
                button_color="#f1f6ff",
                button_hover_color="#ffffff",
                fg_color=THEME["border_strong"],
                text_color=THEME["text_dim"],
                font=ctk.CTkFont("Segoe UI", 12),
            )
            sw.pack(side="left", padx=(0, 12))
            return sw

        self.motion_switch = switch(tr("Animation", "Animasyon"), self.motion_var, self.player.toggle)
        self.auto_switch = switch(
            tr("Auto", "Otomatik"), self._auto_refresh_var, self._on_auto_refresh_toggle
        )
        self.interval_menu = ctk.CTkOptionMenu(
            controls,
            width=75,
            height=36,
            values=list(REFRESH_OPTIONS),
            fg_color=THEME["bg_panel"],
            button_color=THEME["bg_panel"],
            button_hover_color=THEME["bg_hover"],
            dropdown_fg_color=THEME["bg_panel"],
            dropdown_hover_color=THEME["bg_selected"],
            text_color=THEME["text_dim"],
            font=ctk.CTkFont("Segoe UI", 12),
            command=self._on_interval_change,
        )
        self.interval_menu.set(
            next(
                (k for k, v in REFRESH_OPTIONS.items() if v == self.settings.refresh_interval_ms),
                tr("2 s", "2 sn"),
            )
        )
        self.interval_menu.pack(side="left", padx=(0, 5))

        def button(title, glyph, width, cmd, active=False):
            btn = ctk.CTkButton(
                controls,
                text=title,
                image=icon(glyph, "#ffffff" if active else "#bdd0eb"),
                width=width,
                height=36,
                corner_radius=8,
                fg_color=THEME["blue_active"] if active else THEME["bg_panel"],
                hover_color=THEME["blue_active_hover"] if active else THEME["bg_elevated"],
                border_width=0 if active else 1,
                border_color=THEME["border"],
                text_color="#ffffff" if active else THEME["text_dim"],
                font=ctk.CTkFont("Segoe UI", 12, "bold"),
                command=cmd,
            )
            btn.pack(side="left", padx=(8, 0))
            return btn

        self.refresh_btn = button(tr("Refresh", "Yenile"), "refresh", 86, self._manual_refresh)
        self.export_btn = button(tr("Export", "Dışa aktar"), "download", 107, self._export_snapshot)
        self.launch_btn = button(tr("Launch bot", "Bot başlat"), "plus", 107, self._open_launch_dialog)
        self.hub_btn = button(tr("Bot center", "Bot merkezi"), "panel", 120, self.open_hub, True)

        def adapt(event):
            compact = event.width / self._get_window_scaling() < 1050
            if getattr(self, "_compact", None) == compact:
                return
            self._compact = compact
            self.refresh_btn.configure(
                width=38 if compact else 86, text="" if compact else tr("Refresh", "Yenile")
            )
            self.export_btn.configure(
                width=38 if compact else 107, text="" if compact else tr("Export", "Dışa aktar")
            )

        header.bind("<Configure>", adapt, add="+")

    def _build_kpi_strip(self):
        strip = ctk.CTkFrame(self, fg_color="transparent")
        strip.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 14))
        for i in range(4):
            strip.grid_columnconfigure(i, weight=1, uniform="metrics")
        for i, (name, caption, accent) in enumerate(
            (
                ("count", tr("Python processes", "Python süreçleri"), THEME["blue"]),
                ("ram", tr("Total RAM", "Toplam RAM"), THEME["lavender"]),
                ("cpu", tr("Total CPU", "Toplam CPU"), THEME["teal"]),
                ("graph", tr("Resource history", "Kaynak geçmişi"), THEME["text_dim"]),
            )
        ):
            card = ctk.CTkFrame(
                strip,
                fg_color=THEME["bg_panel"],
                corner_radius=14,
                width=1,
                height=122,
                border_width=1,
                border_color=THEME["border"],
            )
            card.grid(row=0, column=i, sticky="ew", padx=(6 if i else 0, 6 if i < 3 else 0))
            card.pack_propagate(False)
            ctk.CTkLabel(
                card, text=caption, height=19, font=ctk.CTkFont("Segoe UI", 13, "bold"), text_color=accent
            ).pack(anchor="w", padx=16, pady=(12, 0))
            if name == "graph":
                self.global_sparkline = SparklineCanvas(
                    card,
                    height=71,
                    width=1,
                    bg=THEME["bg_panel"],
                    line_primary=THEME["teal"],
                    fill_primary="#196473",
                    line_secondary=THEME["lavender"],
                )
                self.global_sparkline.pack(fill="both", expand=True, padx=12, pady=(7, 10))
                continue
            value = ctk.CTkLabel(
                card,
                text="—",
                height=39,
                font=ctk.CTkFont("Segoe UI", 28, "bold"),
                text_color=THEME["text"],
            )
            value.pack(anchor="w", padx=15, pady=(1, 0))
            setattr(self, "kpi_" + name + "_val", value)
            self.player.mount(card, i + 1).place(relx=0.964, rely=0.405, anchor="e")
            sub = ctk.CTkLabel(
                card,
                text=tr("Scanning…", "Taranıyor…"),
                height=18,
                font=ctk.CTkFont("Segoe UI", 11),
                text_color=THEME["text_muted"],
            )
            sub.pack(anchor="w", padx=16, side="bottom", pady=(0, 11))
            setattr(self, "kpi_" + name + "_sub", sub)
            if name != "count":
                meter = ctk.CTkProgressBar(
                    card, height=4, width=1, fg_color="#28364d", progress_color=accent, corner_radius=2
                )
                meter.set(0)
                meter.pack(fill="x", side="bottom", padx=16, pady=(0, 6))
                setattr(self, "kpi_" + name + "_bar", meter)

    def _build_toolbar(self) -> None:
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 14))
        bar.grid_columnconfigure(0, weight=1)

        # Arama kutusu + temizle butonu
        search_wrap = ctk.CTkFrame(
            bar,
            fg_color=THEME["bg_panel"],
            border_width=1,
            border_color=THEME["border"],
            corner_radius=9,
            height=36,
        )
        search_wrap.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        search_wrap.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            search_wrap,
            text="",
            image=icon("search", THEME["text_muted"], 18),
            font=ctk.CTkFont("Segoe UI", 15, "bold"),
            text_color=THEME["text_muted"],
            width=26,
        ).grid(row=0, column=0, padx=(8, 0))

        self.search_entry = ctk.CTkEntry(
            search_wrap,
            placeholder_text=tr(
                "Search script, PID, environment or group…   Ctrl+F",
                "Betik, PID, ortam veya grup ara…   Ctrl+F",
            ),
            fg_color="transparent",
            border_width=0,
            text_color=THEME["text"],
            placeholder_text_color=THEME["text_muted"],
            font=ctk.CTkFont("Segoe UI", 12),
            height=34,
        )
        self.search_entry.grid(row=0, column=1, sticky="ew", padx=2, pady=2)
        self.search_entry.bind("<KeyRelease>", self._on_search_change)
        self.search_entry.bind("<<Paste>>", lambda _e: self.after(10, self._on_search_change))

        self.clear_search_btn = ctk.CTkButton(
            search_wrap,
            text="",
            image=icon("cross", THEME["text_muted"], 14),
            width=28,
            height=26,
            fg_color="transparent",
            hover_color=THEME["bg_elevated"],
            text_color=THEME["text_muted"],
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            command=self._clear_search,
        )
        self.clear_search_btn.grid(row=0, column=2, padx=(0, 4))

        # Kategori filtre segmanı
        self.filter_segment = ctk.CTkSegmentedButton(
            bar,
            values=list(CATEGORY_FILTERS),
            height=36,
            fg_color=THEME["bg_panel"],
            selected_color=THEME["blue_active"],
            selected_hover_color=THEME["blue_active_hover"],
            unselected_color=THEME["bg_panel"],
            unselected_hover_color=THEME["bg_elevated"],
            text_color="#ffffff",
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            command=self._on_category_change,
        )
        self.filter_segment.set(tr("All", "Tümü"))
        self.filter_segment.grid(row=0, column=1, padx=(0, 10))

        # Başlatıcıları gizle & detay paneli düğmesi
        right_opts = ctk.CTkFrame(bar, fg_color="transparent")
        right_opts.grid(row=0, column=2, sticky="e")

        self.groups = ctk.CTkOptionMenu(
            right_opts,
            values=[tr("All groups", "Tüm gruplar")],
            width=135,
            height=34,
            fg_color=THEME["bg_panel"],
            button_color=THEME["bg_elevated"],
            font=ctk.CTkFont("Segoe UI", 12),
            command=lambda _: self._refresh_table_view(),
        )
        self.groups.pack(side="left", padx=(0, 10))
        ctk.CTkCheckBox(
            right_opts,
            text=tr("Hide launchers", "Başlatıcıları gizle"),
            variable=self._hide_launchers_var,
            command=self._on_hide_launchers_toggle,
            font=ctk.CTkFont("Segoe UI", 11),
            text_color=THEME["text_dim"],
            fg_color=THEME["blue"],
            hover_color=THEME["blue_hover"],
            border_color=THEME["border_strong"],
            checkbox_width=17,
            checkbox_height=17,
        ).pack(side="left", padx=(0, 10))

        self.inspector_toggle_btn = ctk.CTkButton(
            right_opts,
            text=tr("Details", "Detaylar"),
            image=icon("panel"),
            width=96,
            height=34,
            fg_color=THEME["bg_panel"],
            hover_color=THEME["bg_elevated"],
            border_width=1,
            border_color=THEME["border"],
            text_color=THEME["text_dim"],
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            command=self._toggle_inspector,
        )
        self.inspector_toggle_btn.pack(side="left")
        if self._inspector_visible:
            self.inspector_toggle_btn.configure(fg_color=THEME["blue_dim"])

    def _build_main_workspace(self) -> None:
        self.workspace = ctk.CTkFrame(self, fg_color="transparent")
        self.workspace.grid(row=3, column=0, sticky="nsew", padx=18, pady=(0, 8))
        self.workspace.grid_rowconfigure(0, weight=1)
        self.workspace.grid_columnconfigure(0, weight=1)

        # ---- SOL PANEL: Süreç Tablosu ----
        table_card = ctk.CTkFrame(
            self.workspace,
            fg_color=THEME["bg_panel"],
            border_width=1,
            border_color=THEME["border"],
            corner_radius=12,
        )
        table_card.grid(row=0, column=0, sticky="nsew")
        table_card.grid_rowconfigure(0, weight=1)
        table_card.grid_columnconfigure(0, weight=1)

        self.tree = ProcessTable(table_card, self)
        self.tree.grid(row=0, column=0, sticky="nsew", padx=(6, 0), pady=(6, 2))

        # Boş durum kaplaması (0 süreç veya eşleşme yokken gösterilir)
        self.empty_overlay = ctk.CTkFrame(table_card, fg_color=THEME["bg_surface"], corner_radius=8)
        self.empty_title = ctk.CTkLabel(
            self.empty_overlay,
            text=tr("No Python processes found", "Çalışan Python süreci bulunamadı"),
            font=ctk.CTkFont("Segoe UI", 15, "bold"),
            text_color=THEME["text_dim"],
        )
        self.empty_title.pack(pady=(24, 4))
        self.empty_sub = ctk.CTkLabel(
            self.empty_overlay,
            text=tr(
                "Launch a Python bot or clear your filters.",
                "Yeni bir Python botu başlatabilir veya aktif filtreleri temizleyebilirsiniz.",
            ),
            font=ctk.CTkFont("Segoe UI", 11),
            text_color=THEME["text_muted"],
        )
        self.empty_sub.pack(pady=(0, 14))
        self.empty_action_btn = ctk.CTkButton(
            self.empty_overlay,
            text=tr("+ Launch bot", "+ Bot Başlat"),
            width=130,
            height=34,
            fg_color=THEME["blue"],
            hover_color=THEME["blue_hover"],
            text_color=THEME["dark_ink"],
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            command=self._open_launch_dialog,
        )
        self.empty_action_btn.pack(pady=(0, 20))

        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.tree.bind("<Button-3>", self._on_right_click)
        self.tree.bind(
            "<Double-1>",
            lambda e: self._on_double_click(e) if self.tree.identify_row(e.y) else self.tree.press(e),
        )

        # ---- SAĞ PANEL: Sekmeli Süreç Müfettişi & Günlük ----
        self.inspector_card = ctk.CTkFrame(
            self.workspace,
            width=368,
            fg_color=THEME["bg_panel"],
            border_width=1,
            border_color=THEME["border"],
            corner_radius=12,
        )
        self.inspector_card.pack_propagate(False)
        self.inspector_card.grid_propagate(False)
        self.inspector_card.grid_rowconfigure(0, weight=1)
        self.inspector_card.grid_columnconfigure(0, weight=1)

        self.inspector_tabs = ctk.CTkTabview(
            self.inspector_card,
            fg_color=THEME["bg_panel"],
            segmented_button_fg_color=THEME["bg_surface"],
            segmented_button_selected_color=THEME["blue_active"],
            segmented_button_selected_hover_color=THEME["blue_active_hover"],
            segmented_button_unselected_color=THEME["bg_surface"],
            segmented_button_unselected_hover_color=THEME["bg_elevated"],
            text_color="#ffffff",
            corner_radius=10,
        )
        self.inspector_tabs.grid(row=0, column=0, sticky="nsew", padx=8, pady=(4, 8))

        tab_genel = self.inspector_tabs.add(tr("General", "Genel"))
        tab_net = self.inspector_tabs.add(tr("Children and network", "Alt süreçler ve ağ"))
        tab_log = self.inspector_tabs.add(tr("Log", "Günlük"))

        self._build_inspector_general(tab_genel)
        self._build_inspector_children_net(tab_net)
        tab_net.bind("<Map>", lambda e: self._request_inspection(), add="+")
        self._build_inspector_log(tab_log)

        if self._inspector_visible:
            self.inspector_card.grid(row=0, column=1, sticky="ns", padx=(10, 0))

        self._update_sort_headings()

    def _build_inspector_general(self, parent: ctk.CTkFrame) -> None:
        parent.grid_rowconfigure(0, weight=1)
        parent.grid_columnconfigure(0, weight=1)

        self.insp_placeholder = ctk.CTkFrame(parent, fg_color=THEME["bg_panel"], corner_radius=0)
        self.insp_placeholder.grid(row=0, column=0, sticky="nsew")
        self.insp_placeholder.grid_columnconfigure(0, weight=1)
        self.insp_placeholder.grid_rowconfigure(0, weight=2)
        self.insp_placeholder.grid_rowconfigure(4, weight=3)
        self.mascot = self.player.mount(self.insp_placeholder, 0)
        self.mascot.grid(row=1, column=0)
        ctk.CTkLabel(
            self.insp_placeholder,
            text=tr("Process inspector", "Süreç inceleyici"),
            height=30,
            font=ctk.CTkFont("Segoe UI", 19, "bold"),
            text_color=THEME["text"],
        ).grid(row=2, column=0, pady=(5, 1))
        ctk.CTkLabel(
            self.insp_placeholder,
            text=tr(
                "Select a process to see resource usage\nand network connections.",
                "Kaynak kullanımını ve bağlantıları görmek\niçin listeden bir süreç seçin.",
            ),
            font=ctk.CTkFont("Segoe UI", 13),
            text_color=THEME["text_muted"],
            justify="center",
        ).grid(row=3, column=0, pady=(2, 6))
        self.keys = ctk.CTkFrame(self.insp_placeholder, fg_color="transparent")
        for key, desc in (
            ("Ctrl + F", tr("Search", "Ara")),
            ("F5", tr("Refresh", "Yenile")),
            (tr("Right-click", "Sağ tık"), tr("Actions", "İşlemler")),
        ):
            ctk.CTkLabel(
                self.keys,
                text=key,
                height=22,
                corner_radius=5,
                padx=6,
                fg_color=THEME["bg_elevated"],
                text_color=THEME["text_dim"],
                font=ctk.CTkFont("Segoe UI", 11, "bold"),
            ).pack(side="left", padx=(8, 4))
            ctk.CTkLabel(
                self.keys,
                text=desc,
                height=22,
                font=ctk.CTkFont("Segoe UI", 11),
                text_color=THEME["text_muted"],
            ).pack(side="left", padx=(0, 5))

        def fit_keys(event):
            if event.height > 359 * self._get_window_scaling():
                self.keys.grid(row=5, column=0, pady=(0, 12))
            else:
                self.keys.grid_remove()

        self.insp_placeholder.bind("<Configure>", fit_keys)

        # Seçili süreç detay gövdesi (kaydırılabilir)
        self.insp_scroll = ctk.CTkScrollableFrame(
            parent,
            fg_color="transparent",
            scrollbar_button_color=THEME["border_strong"],
            scrollbar_button_hover_color=THEME["text_muted"],
        )

        # Üst başlık
        top_box = ctk.CTkFrame(
            self.insp_scroll,
            fg_color=THEME["bg_surface"],
            border_width=1,
            border_color=THEME["border"],
            corner_radius=10,
        )
        top_box.pack(fill="x", pady=(0, 6))

        self.insp_name_lbl = ctk.CTkLabel(
            top_box,
            text="-",
            font=ctk.CTkFont("Segoe UI", 14, "bold"),
            text_color=THEME["text"],
            anchor="w",
            wraplength=267,
            justify="left",
        )
        self.insp_name_lbl.pack(fill="x", padx=12, pady=(8, 2))
        self.insp_group = ctk.CTkButton(
            top_box,
            text=tr("Bot center", "Bot merkezi"),
            height=25,
            anchor="w",
            fg_color=THEME["blue_dim"],
            text_color=THEME["blue"],
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            command=lambda: self.open_hub(True),
        )
        self.insp_group.pack(fill="x", padx=10, pady=3)

        meta_row = ctk.CTkFrame(top_box, fg_color="transparent")
        meta_row.pack(fill="x", padx=12, pady=(0, 8))
        self.insp_status_pill = ctk.CTkLabel(
            meta_row,
            text=tr("Running", "Çalışıyor"),
            font=ctk.CTkFont("Segoe UI", 10, "bold"),
            text_color=THEME["green"],
            fg_color=THEME["green_dim"],
            corner_radius=6,
            padx=8,
            pady=2,
        )
        self.insp_status_pill.pack(side="left")
        self.insp_pid_lbl = ctk.CTkLabel(
            meta_row,
            text="PID: -",
            font=ctk.CTkFont("Consolas", 11),
            text_color=THEME["text_dim"],
        )
        self.insp_pid_lbl.pack(side="left", padx=(10, 0))

        # Hızlı işlem butonları
        quick = ctk.CTkFrame(self.insp_scroll, fg_color="transparent")
        quick.pack(fill="x", pady=(0, 6))
        for col, weight in enumerate((34, 24, 20, 22)):
            quick.grid_columnconfigure(col, weight=weight, uniform="qbtn")

        self.insp_restart_btn = ctk.CTkButton(
            quick,
            text=tr("Restart", "Yeniden başlat"),
            width=1,
            height=29,
            fg_color=THEME["bg_elevated"],
            hover_color=THEME["bg_hover"],
            text_color=THEME["blue"],
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            command=self._restart_selected,
        )
        self.insp_restart_btn.grid(row=0, column=0, sticky="ew", padx=(0, 4))

        self.insp_pause_btn = ctk.CTkButton(
            quick,
            text=tr("Pause", "Duraklat"),
            width=1,
            height=29,
            fg_color=THEME["bg_elevated"],
            hover_color=THEME["bg_hover"],
            text_color=THEME["yellow"],
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            command=self._toggle_pause_selected,
        )
        self.insp_pause_btn.grid(row=0, column=1, sticky="ew", padx=2)

        self.insp_folder_btn = ctk.CTkButton(
            quick,
            text=tr("Location", "Konum"),
            width=1,
            height=29,
            fg_color=THEME["bg_elevated"],
            hover_color=THEME["bg_hover"],
            text_color=THEME["teal"],
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            command=self._open_selected_location,
        )
        self.insp_folder_btn.grid(row=0, column=2, sticky="ew", padx=2)

        self.insp_copy_btn = ctk.CTkButton(
            quick,
            text=tr("Copy", "Kopyala"),
            width=1,
            height=29,
            fg_color=THEME["bg_elevated"],
            hover_color=THEME["bg_hover"],
            text_color=THEME["text"],
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            command=self._copy_selected_command,
        )
        self.insp_copy_btn.grid(row=0, column=3, sticky="ew", padx=(4, 0))

        # Süreç canlı sparkline
        chart_card = ctk.CTkFrame(
            self.insp_scroll,
            fg_color=THEME["bg_surface"],
            border_width=1,
            border_color=THEME["border"],
            corner_radius=10,
        )
        chart_card.pack(fill="x", pady=(0, 6))
        self.proc_sparkline = SparklineCanvas(
            chart_card,
            height=52,
            bg=THEME["bg_surface"],
            line_primary=THEME["teal"],
            fill_primary="#19535f",
            line_secondary=THEME["lavender"],
        )
        self.proc_sparkline.pack(fill="x", padx=8, pady=5)

        # 2x3 kompakt metrik kutuları
        grid_box = ctk.CTkFrame(self.insp_scroll, fg_color="transparent")
        grid_box.pack(fill="x", pady=(0, 6))
        for col in range(3):
            grid_box.grid_columnconfigure(col, weight=1, uniform="stat")

        self._stat_labels: dict[str, ctk.CTkLabel] = {}
        stat_defs = [
            ("cpu", "CPU", 0, 0, THEME["teal"]),
            ("ram", "RAM (RSS)", 0, 1, THEME["lavender"]),
            ("private", tr("Private memory", "Özel Bellek"), 0, 2, THEME["mauve"]),
            ("threads", tr("Threads", "İş Parçacığı"), 1, 0, THEME["blue"]),
            ("handles", tr("Handles", "Tanıtıcı"), 1, 1, THEME["text"]),
            ("priority", tr("Priority", "Öncelik"), 1, 2, THEME["yellow"]),
        ]
        for key, label, r, c, color in stat_defs:
            tile = ctk.CTkFrame(
                grid_box,
                fg_color=THEME["bg_surface"],
                border_width=1,
                border_color=THEME["border"],
                corner_radius=8,
            )
            tile.grid(
                row=r,
                column=c,
                sticky="nsew",
                padx=(0 if c == 0 else 3, 0 if c == 2 else 3),
                pady=(0 if r == 0 else 3, 3 if r == 0 else 0),
            )
            ctk.CTkLabel(
                tile,
                text=label,
                font=ctk.CTkFont("Segoe UI", 11, "bold"),
                text_color=THEME["text_muted"],
            ).pack(anchor="w", padx=8, pady=(4, 0))
            val_lbl = ctk.CTkLabel(
                tile,
                text="-",
                font=ctk.CTkFont("Segoe UI", 12, "bold"),
                text_color=color,
            )
            val_lbl.pack(anchor="w", padx=8, pady=(0, 4))
            self._stat_labels[key] = val_lbl

        # Bilgi satırları
        info_card = ctk.CTkFrame(
            self.insp_scroll,
            fg_color=THEME["bg_surface"],
            border_width=1,
            border_color=THEME["border"],
            corner_radius=10,
        )
        info_card.pack(fill="x", pady=(0, 6))
        self._info_labels: dict[str, ctk.CTkLabel] = {}
        for key, title in (
            ("env", tr("Environment", "Ortam")),
            ("started", tr("Started", "Başlangıç")),
            ("uptime", tr("Uptime", "Çalışma Süresi")),
            ("parent", tr("Parent process", "Üst Süreç")),
            ("io", tr("Disk I/O", "Disk G/Ç")),
            ("script", tr("Script path", "Betik Yolu")),
            ("cwd", tr("Working directory", "Çalışma Dizini")),
            ("exe", tr("Interpreter", "Yorumlayıcı")),
        ):
            row = ctk.CTkFrame(info_card, fg_color="transparent")
            row.pack(fill="x", padx=10, pady=2)
            ctk.CTkLabel(
                row,
                text=title,
                width=102,
                anchor="w",
                font=ctk.CTkFont("Segoe UI", 10, "bold"),
                text_color=THEME["text_muted"],
            ).pack(side="left", anchor="n")
            val = ctk.CTkLabel(
                row,
                text="-",
                anchor="w",
                justify="left",
                wraplength=178,
                font=ctk.CTkFont("Segoe UI", 11),
                text_color=THEME["text"],
            )
            val.pack(side="left", fill="x", expand=True)
            self._info_labels[key] = val
        ctk.CTkFrame(info_card, height=4, fg_color="transparent").pack()

        # Tam komut satırı kutusu
        ctk.CTkLabel(
            self.insp_scroll,
            text=tr("FULL COMMAND LINE", "TAM KOMUT SATIRI"),
            font=ctk.CTkFont("Segoe UI", 10, "bold"),
            text_color=THEME["text_muted"],
            anchor="w",
        ).pack(fill="x", padx=2, pady=(2, 4))
        self.insp_cmd_box = ctk.CTkTextbox(
            self.insp_scroll,
            height=82,
            fg_color=THEME["bg_surface"],
            border_width=1,
            border_color=THEME["border"],
            text_color=THEME["text_dim"],
            font=ctk.CTkFont("Consolas", 12),
            corner_radius=8,
            wrap="word",
        )
        self.insp_cmd_box.pack(fill="x", pady=(0, 4))
        self.insp_cmd_box.configure(state="disabled")

    def _build_inspector_children_net(self, parent: ctk.CTkFrame) -> None:
        parent.grid_rowconfigure(1, weight=1)
        parent.grid_rowconfigure(3, weight=1)
        parent.grid_columnconfigure(0, weight=1)

        self.children_header = ctk.CTkLabel(
            parent,
            text=tr("CHILD PROCESSES (0)", "ALT SÜREÇLER (0)"),
            font=ctk.CTkFont("Segoe UI", 10, "bold"),
            text_color=THEME["blue"],
            anchor="w",
        )
        self.children_header.grid(row=0, column=0, sticky="ew", padx=4, pady=(4, 4))

        self.children_box = ctk.CTkTextbox(
            parent,
            fg_color=THEME["bg_surface"],
            border_width=1,
            border_color=THEME["border"],
            text_color=THEME["text_dim"],
            font=ctk.CTkFont("Consolas", 12),
            corner_radius=8,
            wrap="none",
        )
        self.children_box.grid(row=1, column=0, sticky="nsew", padx=2, pady=(0, 10))
        self.children_box.configure(state="disabled")

        self.conn_header = ctk.CTkLabel(
            parent,
            text=tr("NETWORK CONNECTIONS (0)", "AĞ BAĞLANTILARI (0)"),
            font=ctk.CTkFont("Segoe UI", 10, "bold"),
            text_color=THEME["teal"],
            anchor="w",
        )
        self.conn_header.grid(row=2, column=0, sticky="ew", padx=4, pady=(0, 4))

        self.conn_box = ctk.CTkTextbox(
            parent,
            fg_color=THEME["bg_surface"],
            border_width=1,
            border_color=THEME["border"],
            text_color=THEME["text_dim"],
            font=ctk.CTkFont("Consolas", 12),
            corner_radius=8,
            wrap="none",
        )
        self.conn_box.grid(row=3, column=0, sticky="nsew", padx=2, pady=(0, 4))
        self.conn_box.configure(state="disabled")

    def _build_inspector_log(self, parent: ctk.CTkFrame) -> None:
        parent.grid_rowconfigure(1, weight=1)
        parent.grid_columnconfigure(0, weight=1)

        top = ctk.CTkFrame(parent, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=2, pady=(4, 6))
        ctk.CTkLabel(
            top,
            text=tr("LIVE EVENT LOG", "CANLI OLAY GÜNLÜĞÜ"),
            font=ctk.CTkFont("Segoe UI", 10, "bold"),
            text_color=THEME["mauve"],
        ).pack(side="left", padx=2)
        ctk.CTkButton(
            top,
            text=tr("Clear", "Temizle"),
            width=68,
            height=24,
            fg_color=THEME["bg_elevated"],
            hover_color=THEME["bg_hover"],
            text_color=THEME["text_dim"],
            font=ctk.CTkFont("Segoe UI", 10, "bold"),
            command=self._clear_event_log,
        ).pack(side="right")

        self.log_box = ctk.CTkTextbox(
            parent,
            fg_color=THEME["bg_surface"],
            border_width=1,
            border_color=THEME["border"],
            text_color=THEME["text_dim"],
            font=ctk.CTkFont("Consolas", 12),
            corner_radius=8,
            wrap="word",
        )
        self.log_box.grid(row=1, column=0, sticky="nsew", padx=2, pady=(0, 4))
        self.log_box.configure(state="disabled")

    def _build_bottom_bar(self) -> None:
        bar = ctk.CTkFrame(
            self,
            fg_color=THEME["bg_panel"],
            corner_radius=0,
        )
        bar.grid(row=4, column=0, sticky="ew")
        bar.grid_columnconfigure(0, weight=1)

        ctk.CTkFrame(bar, height=1, fg_color=THEME["border"], corner_radius=0).grid(
            row=0, column=0, columnspan=2, sticky="ew"
        )

        # Sol durum / bildirim alanı
        left = ctk.CTkFrame(bar, fg_color="transparent")
        left.grid(row=1, column=0, sticky="w", padx=18, pady=10)

        self.tray_btn = ctk.CTkButton(
            left,
            text=tr("Hide to tray", "Tepsiye al"),
            width=82,
            height=32,
            corner_radius=8,
            fg_color=THEME["bg_elevated"],
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            command=self.tray.hide,
        )
        self.tray_btn.pack(side="left", padx=(0, 12))
        self.summary_lbl = ctk.CTkLabel(
            left,
            text=tr("Showing 0 • Selected 0", "Gösterilen: 0 • Seçili: 0"),
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            text_color=THEME["text_dim"],
        )
        self.summary_lbl.pack(side="left")

        self.toast_lbl = ctk.CTkLabel(
            self,
            fg_color=THEME["bg_elevated"],
            bg_color=THEME["bg_panel"],
            corner_radius=9,
            padx=16,
            pady=7,
            wraplength=650,
            text="",
            font=ctk.CTkFont("Segoe UI", 11),
            text_color=THEME["green"],
        )
        self.toast_lbl.bind("<Button-1>", lambda e: self.toast_lbl.place_forget())

        # Sağ işlem butonları
        actions = ctk.CTkFrame(bar, fg_color="transparent")
        actions.grid(row=1, column=1, sticky="e", padx=18, pady=10)

        self.btn_restart = ctk.CTkButton(
            actions,
            text=tr("Restart", "Yeniden başlat"),
            image=icon("refresh", THEME["blue"], 15),
            width=126,
            height=34,
            fg_color=THEME["bg_elevated"],
            hover_color=THEME["bg_hover"],
            border_width=1,
            border_color=THEME["border"],
            text_color=THEME["blue"],
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            state="disabled",
            command=self._restart_selected,
        )
        self.btn_restart.pack(side="left", padx=(0, 8))

        self.btn_terminate = ctk.CTkButton(
            actions,
            text=tr("End selected", "Seçileni kapat"),
            image=icon("stop", THEME["red"], 15),
            width=128,
            height=34,
            fg_color=THEME["red_dim"],
            text_color_disabled="#ae7b89",
            hover_color="#572838",
            text_color=THEME["red"],
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            state="disabled",
            command=lambda: self._kill_selected(force=False, kill_tree=False),
        )
        self.btn_terminate.pack(side="left", padx=(0, 8))

        self.btn_force_tree = ctk.CTkButton(
            actions,
            text=tr("Force quit tree", "Altlarıyla zorla kapat"),
            image=icon("tree", THEME["red"], 15),
            width=118,
            height=34,
            fg_color=THEME["red_dim"],
            hover_color="#522637",
            border_width=1,
            border_color="#613348",
            text_color_disabled="#ae7b89",
            text_color=THEME["red"],
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            state="disabled",
            command=lambda: self._kill_selected(force=True, kill_tree=True),
        )
        self.btn_force_tree.pack(side="left", padx=(0, 8))

        self.btn_kill_all = ctk.CTkButton(
            actions,
            text=tr("End all", "Tümünü kapat"),
            width=112,
            height=34,
            fg_color=THEME["bg_elevated"],
            hover_color=THEME["red_dim"],
            border_width=1,
            border_color=THEME["border_strong"],
            text_color=THEME["text_dim"],
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            state="disabled",
            command=self._kill_all_filtered,
        )
        self.btn_kill_all.pack(side="left")

    def _build_context_menu(self) -> None:
        menu_cfg = {
            "tearoff": 0,
            "bg": THEME["bg_panel"],
            "fg": THEME["text"],
            "activebackground": THEME["bg_selected"],
            "activeforeground": "#ffffff",
            "bd": 0,
            "relief": "flat",
            "font": ("Segoe UI", 10),
        }
        self.context_menu = tk.Menu(self, **menu_cfg)
        self.context_menu.add_command(
            label=tr("Open in bot center", "Bot merkezinde aç"), command=lambda: self.open_hub(True)
        )
        self.context_menu.add_command(
            label=tr("↻  Restart", "↻  Yeniden Başlat"), command=self._restart_selected
        )
        self.context_menu.add_command(
            label=tr("⏸  Pause / Resume", "⏸  Duraklat / Devam Ettir"),
            command=self._toggle_pause_selected,
        )
        self.context_menu.add_separator()
        self.context_menu.add_command(
            label=tr("📂  Open file location", "📂  Dosya Konumunu Aç"),
            command=self._open_selected_location,
        )
        self.context_menu.add_command(
            label=tr("📋  Copy full command", "📋  Tam Komutu Kopyala"),
            command=self._copy_selected_command,
        )
        self.context_menu.add_command(
            label=tr("🔢  Copy PID", "🔢  PID Kopyala"), command=self._copy_selected_pid
        )

        if PRIORITY_OPTIONS:
            self.priority_menu = tk.Menu(self.context_menu, **menu_cfg)
            for label, val in PRIORITY_OPTIONS:
                self.priority_menu.add_command(
                    label=label,
                    command=lambda pval=val: self._set_selected_priority(pval),
                )
            self.context_menu.add_cascade(
                label=tr("⚙  Set priority", "⚙  Öncelik Ayarla"), menu=self.priority_menu
            )

        self.context_menu.add_separator()
        self.context_menu.add_command(
            label=tr("■  End process", "■  Süreci Kapat (Nazik)"),
            command=lambda: self._kill_selected(force=False, kill_tree=False),
        )
        self.context_menu.add_command(
            label=tr("⚡  Force quit", "⚡  Zorla Kapat (Kill)"),
            command=lambda: self._kill_selected(force=True, kill_tree=False),
        )
        self.context_menu.add_command(
            label=tr(
                "☠  End process tree (including children)", "☠  Süreç Ağacını Kapat (+Alt Süreçler)"
            ),
            command=lambda: self._kill_selected(force=True, kill_tree=True),
        )

    def _bind_shortcuts(self) -> None:
        self.bind("<F5>", lambda _e: self._manual_refresh())
        self.bind("<Control-f>", self._focus_search)
        self.bind("<Control-F>", self._focus_search)
        self.bind("<Delete>", self._on_delete_key)
        self.bind("<Shift-Delete>", self._on_shift_delete_key)
        self.bind("<Control-c>", self._on_ctrl_c)
        self.bind("<Control-C>", self._on_ctrl_c)

    # -------------------------------------------------------------------------
    # ARKA PLAN TARAMA & SONUÇ KUYRUĞU
    # -------------------------------------------------------------------------

    def record_group(self, rec):
        p = self.fleet.index.get(path_key(rec.script_path))
        return p.group if p else (Path(rec.script_path).parent.name or tr("Other", "Diğer"))

    def row_status(self, rec):
        p = self.fleet.index.get(path_key(rec.script_path))
        state = self.fleet.state.get(p.uid) if p else None
        if state and rec.status != "stopped":
            if state[5]:
                return tr("No heartbeat", "Sinyal yok")
            if state[6]:
                return tr("Warning", "Uyarı")
        return rec.status_label

    def open_hub(self, selected=False):
        pids = self._selected_pids() if selected else []
        rec = self._records_by_pid.get(pids[0]) if pids else None
        if self.hub is None or not self.hub.winfo_exists():
            self.hub = Hub(self, rec)
        else:
            if rec:
                self.hub.choose(record=rec)
            self.hub.deiconify()
        self.hub.lift()
        self.hub.focus_set()

    def fleet_action(self, action, *args):
        if self._closing or self.fleet.closing or getattr(self, "_close_pending", False):
            return
        if action in ("tick", "observe") and action in self._busy_fleet:
            return
        self._busy_fleet.add(action)

        def run():
            try:
                value = None
                if action == "read_history":
                    series, minutes, _ = args[0]
                    value = (args[0], self.fleet.history.read(series, minutes))
                elif action == "clear_history":
                    self.fleet.history.clear(args[0])
                elif action == "shutdown":
                    for uid, rt in list(self.fleet.live.items()):
                        if rt.proc or rt.next_try:
                            self.fleet.stop(uid)
                else:
                    getattr(self.fleet, action)(*args)
                    if action == "save":
                        value = args[0].uid
                self._result_queue.put(("fleet", (action, True, value)))
            except Exception as exc:
                self._result_queue.put(("fleet", (action, False, clean(str(exc)))))

        self._supervisor.submit(run)

    def _collect_widgets(self):
        if self._closing:
            return
        self._collections += 1
        if self._collections % 120 == 0:
            gc.collect(2)
        elif self._collections % 12 == 0:
            gc.collect(1)
        elif gc.get_count()[0] >= 700:
            gc.collect(0)
        self.after(1100, self._collect_widgets)

    def _fleet_tick(self):
        if self._closing:
            return
        if self.fleet.profiles:
            self.fleet_action("tick")
        self.after(650, self._fleet_tick)

    def _notice(self, level, msg):
        self.notices.appendleft(f"{time.strftime('%H:%M:%S')}   {msg}")
        self._push_event("error" if level in ("warning", "error") else "action", msg)
        if self.hub and self.hub.winfo_exists():
            self.hub.message(msg, level)
        if self.tray.visible:
            if level in ("warning", "error"):
                self.tray.alert()
        elif self.winfo_viewable():
            self._show_toast(msg, level=level)

    def _fleet_result(self, op, ok, value):
        self._busy_fleet.discard(op)
        if not ok:
            if op == "shutdown":
                self.fleet.closing = False
            self._notice("error", value or tr("Action failed.", "İşlem tamamlanamadı."))
            return
        if op == "shutdown":
            self._finish_close()
            return
        if self.hub and self.hub.winfo_exists():
            if op in ("save", "remove"):
                self.hub.choose(value)
                self.hub.message(
                    tr("Profile saved.", "Profil kaydedildi.")
                    if value
                    else tr("Profile removed.", "Profil kaldırıldı.")
                )
            elif op == "read_history":
                key, points = value
                if self.hub.last_history == key:
                    self.hub.points = points
                    self.hub.caption.configure(
                        text=f"{len(points)}{tr(' samples   ·   Every minute   ·   Local time', ' örnek   ·   Dakikada bir ölçüm   ·   Yerel saat')}"
                    )
                    self.hub.plot()
            elif op == "clear_history":
                self.hub.last_history = None
                self.hub.sync()
            elif op in ("start", "stop", "restart"):
                self.hub.sync()
        if op in ("save", "remove", "start", "stop", "restart"):
            self._trigger_scan()
        if op in ("tick", "observe") and self.winfo_viewable():
            status = {k: v[5:] for k, v in self.fleet.state.items()}
            if self._previous_status != status:
                self._previous_status = status
                self._refresh_table_view()

    def _on_close(self):
        if self._closing or self.fleet.closing or getattr(self, "_close_pending", False):
            return
        if not self.fleet.profiles and not self._busy_fleet.intersection({"save", "start", "restart"}):
            self._finish_close()
            return
        # Drain queued actions before closing. Confirm any active jobs on the UI thread.
        self._close_pending = True
        self._supervisor.submit(lambda: self._result_queue.put(("confirm_close", None)))

    def _confirm_close(self):
        self._close_pending = False
        self.fleet.closing = True
        active = sum(bool(rt.proc or rt.next_try) for rt in self.fleet.live.values())
        if active:
            answer = messagebox.askyesnocancel(
                tr("Quit PyReader", "PyReader’ı kapat"),
                f"{active}{tr(' managed profiles active. Stop bots and child processes before quitting?\n\nYes  ·  Stop and quit\nNo  ·  Keep running in the tray\nCancel  ·  Keep the window open', ' yönetilen profil etkin. Botlar ve alt süreçleri durdurulup çıkılsın mı?\n\nEvet  ·  Durdur ve çık\nHayır  ·  Tepside çalışmaya devam et\nİptal  ·  Pencereyi açık tut')}",
                default=messagebox.CANCEL,
                parent=self,
            )
            if answer is not True:
                self.fleet.closing = False
                if answer is False:
                    self.tray.hide()
                return
            self.fleet.closing = False
            self.fleet_action("shutdown")
            self.fleet.closing = True
        else:
            self._finish_close()

    def _trigger_scan(self) -> None:
        if self._closing:
            return
        if self._scan_timer_id is not None:
            try:
                self.after_cancel(self._scan_timer_id)
            except tk.TclError:
                pass
            self._scan_timer_id = None

        if not self._scan_in_flight:
            self._scan_in_flight = True
            target_pid = (
                self._inspected_pid if self.winfo_viewable() and self._inspector_visible else None
            )
            self._executor.submit(self._run_scan_worker, target_pid, False)

        if self._auto_refresh_var.get():
            self._scan_timer_id = self.after(self.settings.refresh_interval_ms, self._trigger_scan)

    def _run_scan_worker(self, inspect_pid: Optional[int], network: bool) -> None:
        priority = interactive_priority()
        try:
            snapshot = self.engine.scan(inspect_pid=inspect_pid, network=network)
            self._result_queue.put(("snapshot", snapshot))
        except Exception as exc:
            self._result_queue.put(("error", f"{tr('Scan failed: ', 'Tarama hatası: ')}{exc}"))
        finally:
            restore_priority(priority)

    def _attach_network_detail(self, snapshot):
        if not (
            self.winfo_viewable()
            and self._inspector_visible
            and self._inspected_pid
            and self.inspector_tabs.get() == tr("Children and network", "Alt süreçler ve ağ")
        ):
            return snapshot
        record = next((r for r in snapshot.records if r.pid == self._inspected_pid), None)
        if not record:
            return snapshot
        key = record.pid, record.create_time
        cached = self._detail_birth == key and self._recent_detail is not None
        busy = (
            snapshot.system_cpu_percent >= 90
            or snapshot.system_ram_percent >= 94
            or self.player.target_fps < 60
        )
        period = max(5 if busy else 0.75, self.settings.refresh_interval_ms / 1000 - 0.1)
        if self._detail_job is None and (
            not cached or time.monotonic() - self._recent_detail_time >= period
        ):
            self._detail_job = key

            def collect():
                try:
                    detail = self.engine.network_detail(*key)
                except Exception:
                    detail = None
                self._result_queue.put(("network", (key, detail)))

            self._executor.submit(collect)
        return replace(snapshot, detail=self._recent_detail) if cached else snapshot

    def _apply_network(self, key, detail):
        self._detail_job = None
        if (
            not self.winfo_viewable()
            or not self._inspector_visible
            or self.inspector_tabs.get() != tr("Children and network", "Alt süreçler ve ağ")
        ):
            return
        r = self._records_by_pid.get(self._inspected_pid)
        if not r:
            return
        if key != (r.pid, r.create_time):
            self._attach_network_detail(self._latest_snapshot)
            return
        self._detail_birth = key
        self._recent_detail = detail
        self._recent_detail_time = time.monotonic()
        if detail and self._latest_snapshot:
            self._latest_snapshot = replace(self._latest_snapshot, detail=detail)
            self._refresh_inspector(detail)
        elif not detail:
            self._set_textbox(
                self.conn_box, tr("Network details unavailable.", "Bağlantı bilgisi alınamadı.")
            )
            self._set_textbox(
                self.children_box,
                tr("Child process details unavailable.", "Alt süreç bilgisi alınamadı."),
            )

    def _poll_results(self) -> None:
        if self._closing:
            return
        try:
            while not self._closing:
                kind, payload = self._result_queue.get_nowait()
                if kind == "snapshot":
                    self.fleet_action("observe", payload)
                    self._scan_in_flight = False
                    self._apply_snapshot(self._attach_network_detail(payload))
                    if self._scan_pending:
                        self._scan_pending = False
                        self._trigger_scan()
                elif kind == "network":
                    self._apply_network(*payload)
                elif kind == "notice":
                    self._notice(*payload)
                elif kind == "fleet":
                    self._fleet_result(*payload)
                elif kind == "confirm_close":
                    self._confirm_close()
                elif kind == "action_done":
                    ok, msg = payload
                    self._show_toast(clean(msg), level="success" if ok else "error")
                    self._push_event("action" if ok else "error", clean(msg))
                    self._trigger_scan()
                elif kind == "error":
                    self._scan_in_flight = False
                    self._show_toast(clean(str(payload)), level="error")
        except queue.Empty:
            pass
        if not self._closing:
            self.after(80, self._poll_results)

    # -------------------------------------------------------------------------
    # EKRAN GÜNCELLEME (TİTREŞİMSİZ DIFF)
    # -------------------------------------------------------------------------

    def _hide_view(self, event):
        if event.widget is self:
            self.player.targets = ()

    def _restore_view(self, event):
        if event.widget is not self or self._closing:
            return
        self.player._layout_changed(event)
        if self._deferred_paint and self._latest_snapshot:
            self._deferred_paint = False
            self._render_event_log()
            self._apply_snapshot(self._latest_snapshot, replay=True)
            if self._inspected_pid is not None:
                self._request_inspection()

    def _request_inspection(self):
        if not self._inspector_visible or not self._inspected_pid or self._closing:
            return
        if self._scan_in_flight:
            self._scan_pending = True
        else:
            self._trigger_scan()

    def _apply_snapshot(self, snap: ScanSnapshot, replay=False) -> None:
        self._latest_snapshot = snap
        self._records_by_pid = {r.pid: r for r in snap.records}

        # Olay günlüğüne yeni yaşam döngüsü olaylarını ekle
        if snap.events and not replay:
            for ev in snap.events:
                self._event_log.appendleft(ev)
        if not self.winfo_viewable():
            self._deferred_paint = True
            return
        if snap.events and not replay:
            self._render_event_log()

        # KPI kartlarını güncelle
        visible_base = [
            r for r in snap.records if not (self._hide_launchers_var.get() and r.is_launcher_stub)
        ]
        bot_count = sum(1 for r in visible_base if r.category == "bot")
        mod_count = sum(1 for r in visible_base if r.category == "module")
        other_count = len(visible_base) - bot_count - mod_count

        configure_changed(self.kpi_count_val, text=str(len(visible_base)))
        configure_changed(
            self.kpi_count_sub,
            text=f"{bot_count}{tr(' scripts   ·   ', ' betik   ·   ')}{mod_count}{tr(' modules   ·   ', ' modül   ·   ')}{other_count}{tr(' other', ' diğer')}",
        )

        configure_changed(
            self.kpi_ram_val,
            text=("~" if any(r.estimated and not r.is_launcher_stub for r in snap.records) else "")
            + format_bytes(snap.total_ram_bytes),
        )
        py_ram_ratio = (
            min(1.0, snap.total_ram_bytes / snap.system_ram_total) if snap.system_ram_total > 0 else 0.0
        )
        self.player.meter(self.kpi_ram_bar, py_ram_ratio)
        configure_changed(
            self.kpi_ram_sub,
            text=(
                f"{tr('System: ', 'Sistem: ')}{format_bytes(snap.system_ram_used)} / {format_bytes(snap.system_ram_total)} ({percent(snap.system_ram_percent, 0)})"
            ),
        )

        configure_changed(self.kpi_cpu_val, text=f"{snap.total_cpu_percent:.1f}%")
        self.player.meter(self.kpi_cpu_bar, min(1.0, snap.total_cpu_percent / 100.0))
        configure_changed(
            self.kpi_cpu_sub,
            text=f"{tr('System ', 'Sistem ')}{percent(snap.system_cpu_percent, 1)}   ·   {snap.logical_cpus}{tr(' logical processors', ' mantıksal işlemci')}",
        )

        # Global sparkline
        with self.engine._lock:
            cpu_hist = list(self.engine.global_cpu_history)
            ram_hist = list(self.engine.global_ram_history)
        if len(cpu_hist) < 2:
            cpu_hist = [snap.total_cpu_percent, snap.total_cpu_percent]
            ram_hist = [snap.total_ram_bytes / (1024 * 1024)] * 2
        self.global_sparkline.update_data(
            cpu_hist,
            ram_hist,
            label1=f"● CPU {snap.total_cpu_percent:.1f}%",
            label2=f"● RAM {format_bytes(snap.total_ram_bytes)}",
            fixed_max1=max(25.0, max(cpu_hist, default=25.0) * 1.15),
        )

        # Tablo görünümünü güncelle
        self._refresh_table_view()

        # Seçili süreç detay panelini güncelle
        if self._inspector_visible:
            self._refresh_inspector(snap.detail)

    def _refresh_table_view(self) -> None:
        if self._latest_snapshot is None:
            return

        options = [
            tr("All groups", "Tüm gruplar"),
            *sorted(
                {self.record_group(r) for r in self._latest_snapshot.records}
                | {p.group for p in self.fleet.profiles.values()},
                key=str.casefold,
            ),
        ]
        if options != self._group_options:
            self.groups.configure(values=options)
            self._group_options = options
            if self.groups.get() not in options:
                self.groups.set(options[0])
        group = self.groups.get()
        query = self._search_query.strip().lower()
        cat = self._category_filter
        hide_stubs = self._hide_launchers_var.get()

        filtered: list[ProcessRecord] = []
        for rec in self._latest_snapshot.records:
            if group != tr("All groups", "Tüm gruplar") and self.record_group(rec) != group:
                continue
            if hide_stubs and rec.is_launcher_stub:
                continue
            if cat == tr("Bot / Script", "Bot / Betik") and rec.category != "bot":
                continue
            elif cat == tr("Module", "Modül") and rec.category != "module":
                continue
            elif cat == tr("Other", "Diğer") and rec.category != "other":
                continue

            if query:
                haystack = (
                    f"{rec.pid} {rec.display_name} {rec.env_label} "
                    f"{rec.folder_label} {self.record_group(rec)} {self.row_status(rec)}"
                ).lower()
                if query not in haystack:
                    continue
            filtered.append(rec)

        # Sıralama
        filtered.sort(key=self._sort_key, reverse=self._sort_reverse)
        self._filtered_records = filtered

        self.tree.set_data(filtered)

        # Boş durum kaplaması
        if not filtered:
            if query or cat != tr("All", "Tümü"):
                self.empty_title.configure(
                    text=tr("No matching processes", "Filtreyle eşleşen süreç yok")
                )
                self.empty_sub.configure(
                    text=tr(
                        "Try a different search or clear the filters.",
                        "Arama terimini değiştirebilir veya filtreyi sıfırlayabilirsiniz.",
                    )
                )
                self.empty_action_btn.configure(
                    text=tr("Clear filters", "Filtreyi Temizle"), command=self._reset_filters
                )
            else:
                self.empty_title.configure(
                    text=tr("No Python processes found", "Çalışan Python süreci bulunamadı")
                )
                self.empty_sub.configure(
                    text=tr(
                        "Use the button below to launch a Python bot.",
                        "Yeni bir Python botu başlatmak için aşağıdaki butonu kullanabilirsiniz.",
                    )
                )
                self.empty_action_btn.configure(
                    text=tr("+ Launch bot", "+ Bot Başlat"), command=self._open_launch_dialog
                )
            self.empty_overlay.place(relx=0.5, rely=0.5, anchor="center")
        else:
            self.empty_overlay.place_forget()

        self._update_selection_state()

    def _sort_key(self, rec: ProcessRecord) -> Any:
        col = self._sort_col
        if col == "pid":
            return rec.pid
        if col == "status":
            return self.row_status(rec).lower()
        if col == "group":
            return self.record_group(rec).casefold()
        if col == "name":
            return rec.display_name.lower()
        if col == "cpu":
            return rec.tree_cpu
        if col == "ram":
            return rec.tree_ram
        if col == "uptime":
            return rec.uptime_seconds
        if col == "env":
            return rec.env_label.lower()
        if col == "folder":
            return rec.folder_label.lower()
        return rec.tree_ram

    def _sort_by(self, col_id: str) -> None:
        if self._sort_col == col_id:
            self._sort_reverse = not self._sort_reverse
        else:
            self._sort_col = col_id
            self._sort_reverse = col_id in ("ram", "cpu", "uptime")
        self.tree.top = 0
        self.settings.sort_col = self._sort_col
        self.settings.sort_reverse = self._sort_reverse
        self._update_sort_headings()
        self._refresh_table_view()

    def _update_sort_headings(self) -> None:
        self.tree.schedule()

    def _selected_pids(self) -> list[int]:
        pids: list[int] = []
        for iid in self.tree.selection():
            try:
                pid = int(iid)
                if pid in self._records_by_pid:
                    pids.append(pid)
            except ValueError:
                pass
        return pids

    def _on_tree_select(self, _event: Any = None) -> None:
        pids = self._selected_pids()
        new_inspected = pids[0] if pids else None
        changed = new_inspected != self._inspected_pid
        self._inspected_pid = new_inspected
        self._update_selection_state()
        if not self._inspector_visible:
            return
        self._refresh_inspector(
            self._latest_snapshot.detail
            if (
                self._latest_snapshot
                and self._latest_snapshot.detail
                and self._latest_snapshot.detail.pid == new_inspected
            )
            else None
        )
        # Yeni bir PID seçildiyse detaylarını gecikmeden çek
        if changed and new_inspected is not None:
            self._request_inspection()

    def _update_selection_state(self) -> None:
        pids = self._selected_pids()
        sel_count = len(pids)
        shown = len(self._filtered_records)
        total = len(self._latest_snapshot.records) if self._latest_snapshot else 0
        if sel_count > 0:
            sel_ram = sum(self._records_by_pid[p].tree_ram for p in pids if p in self._records_by_pid)
            sel_txt = f"{sel_count} ({format_bytes(sel_ram)})"
        else:
            sel_txt = "0"
        moment = (
            time.strftime("%H:%M:%S", time.localtime(self._latest_snapshot.timestamp))
            if self._latest_snapshot
            else "—"
        )
        key = (shown, total, sel_txt, moment)
        if self._last_selection == key:
            return
        self._last_selection = key
        self.summary_lbl.configure(
            text=f"{shown} / {total}{tr(' processes    ·    ', ' süreç    ·    ')}{sel_txt}{tr(' selected    ·    Last scan ', ' seçili    ·    Son ölçüm ')}{moment}"
        )

        has_sel = sel_count > 0
        configure_changed(self.btn_restart, state="normal" if sel_count == 1 else "disabled")
        configure_changed(
            self.btn_terminate,
            state="normal" if has_sel else "disabled",
            text=f"{tr('End selected (', 'Seçileni kapat (')}{sel_count})"
            if sel_count > 1
            else tr("End selected", "Seçileni kapat"),
        )
        configure_changed(self.btn_force_tree, state="normal" if has_sel else "disabled")
        configure_changed(self.btn_kill_all, state="normal" if shown > 0 else "disabled")

    def _refresh_inspector(self, detail: Optional[ProcessDetail]) -> None:
        pid = self._inspected_pid
        rec = self._records_by_pid.get(pid) if pid is not None else None

        if self._old_placeholder == (rec is None) and rec is None:
            return
        changed = self._old_placeholder != (rec is None)
        self._old_placeholder = rec is None
        if rec is None:
            self.insp_scroll.grid_forget()
            self.insp_placeholder.grid(row=0, column=0, sticky="nsew")
            self._set_textbox(
                self.children_box,
                tr(
                    "Select a process to see its child processes.",
                    "Bir süreç seçildiğinde alt süreçler burada görünür.",
                ),
            )
            self._set_textbox(
                self.conn_box,
                tr(
                    "Select a process to see its network connections.",
                    "Bir süreç seçildiğinde ağ bağlantıları burada görünür.",
                ),
            )
            configure_changed(self.children_header, text=tr("CHILD PROCESSES (0)", "ALT SÜREÇLER (0)"))
            configure_changed(self.conn_header, text=tr("NETWORK CONNECTIONS (0)", "AĞ BAĞLANTILARI (0)"))
            return

        if changed:
            self.insp_placeholder.grid_forget()
            self.insp_scroll.grid(row=0, column=0, sticky="nsew")

        configure_changed(self.insp_name_lbl, text=rec.display_name)
        configure_changed(
            self.insp_group,
            text=f"{tr('Bot center   ›   ', 'Bot merkezi   ›   ')}{self.record_group(rec)[:19]}    ·   +{rec.billed_children} alt",
        )
        child_hint = f"    ·    {rec.children_count} alt" if rec.children_count > 0 else ""
        configure_changed(self.insp_pid_lbl, text=f"PID {rec.pid}{child_hint}")

        if rec.status == "stopped":
            configure_changed(
                self.insp_status_pill,
                text=tr("● Paused", "● Duraklatıldı"),
                text_color=THEME["yellow"],
                fg_color=THEME["yellow_dim"],
            )
            configure_changed(self.insp_pause_btn, text=tr("Resume", "Devam"), text_color=THEME["green"])
        else:
            dot = "○" if rec.is_windowless else "●"
            configure_changed(
                self.insp_status_pill,
                text=f"{dot} {self.row_status(rec)}",
                text_color=THEME["teal"] if rec.is_windowless else THEME["green"],
                fg_color=THEME["blue_dim"] if rec.is_windowless else THEME["green_dim"],
            )
            configure_changed(
                self.insp_pause_btn, text=tr("Pause", "Duraklat"), width=1, text_color=THEME["yellow"]
            )

        # Süreç sparkline
        with self.engine._lock:
            hist = list(self.engine.pid_history.get(rec.pid, []))
        cpus = [pt[0] for pt in hist]
        rams = [pt[1] for pt in hist]
        if len(cpus) < 2:
            cpus = [rec.tree_cpu, rec.tree_cpu]
            rams = [rec.tree_ram / (1024 * 1024)] * 2
        self.proc_sparkline.update_data(
            cpus,
            rams,
            label1=f"● CPU {rec.tree_cpu:.1f}%",
            label2=f"● RAM {format_bytes(rec.tree_ram)}",
            fixed_max1=max(20.0, max(cpus) * 1.2),
        )

        # Metrik kutuları
        configure_changed(self._stat_labels["cpu"], text=f"{rec.cpu_percent:.1f}%")
        configure_changed(self._stat_labels["ram"], text=format_bytes(rec.ram_bytes))
        configure_changed(self._stat_labels["private"], text=format_bytes(rec.ram_private_bytes))
        configure_changed(self._stat_labels["threads"], text=str(rec.num_threads))
        configure_changed(self._stat_labels["handles"], text=str(rec.num_handles))
        configure_changed(self._stat_labels["priority"], text=rec.priority_label)

        # Bilgi satırları
        configure_changed(self._info_labels["env"], text=rec.env_label)
        configure_changed(self._info_labels["started"], text=format_timestamp(rec.create_time))
        configure_changed(self._info_labels["uptime"], text=format_uptime(rec.uptime_seconds))
        configure_changed(self._info_labels["script"], text=rec.script_path or "-")
        configure_changed(self._info_labels["cwd"], text=rec.cwd or "-")
        configure_changed(self._info_labels["exe"], text=rec.exe or "-")

        if detail and detail.pid == rec.pid:
            configure_changed(self._info_labels["parent"], text=detail.parent_name)
            configure_changed(
                self._info_labels["io"],
                text=f"↓ {format_bytes(detail.io_read_bytes)}  /  ↑ {format_bytes(detail.io_write_bytes)}",
            )

            if not detail.network:
                self._set_textbox(
                    self.insp_cmd_box,
                    f"{rec.name}   ·   {rec.display_name}{tr('  (arguments hidden)', '  (argümanlar gizli)')}",
                )
                if self.inspector_tabs.get() == tr("Children and network", "Alt süreçler ve ağ"):
                    configure_changed(self.children_header, text=tr("CHILD PROCESSES", "ALT SÜREÇLER"))
                    configure_changed(self.conn_header, text=tr("NETWORK CONNECTIONS", "AĞ BAĞLANTILARI"))
                    self._set_textbox(self.children_box, tr("Loading…", "Yükleniyor…"))
                    self._set_textbox(self.conn_box, tr("Loading…", "Yükleniyor…"))
                return

            # Alt süreçler sekmesi
            configure_changed(
                self.children_header,
                text=f"{tr('CHILD PROCESSES (', 'ALT SÜREÇLER (')}{len(detail.children)})",
            )
            if detail.children:
                lines = [
                    f"[{c['pid']:>6}] {c['name']:<20} {c['ram']:>9}  ({c['status']})"
                    for c in detail.children
                ]
                self._set_textbox(self.children_box, "\n".join(lines))
            else:
                self._set_textbox(
                    self.children_box, tr("No child processes.", "Bu sürece bağlı alt süreç yok.")
                )

            # Ağ bağlantıları sekmesi
            configure_changed(
                self.conn_header,
                text=f"{tr('NETWORK CONNECTIONS (', 'AĞ BAĞLANTILARI (')}{len(detail.connections)})",
            )
            if detail.connections:
                lines = [
                    f"{c['proto']:<3} {c['local']:<21} → {c['remote']:<21} [{c['status']}]"
                    for c in detail.connections
                ]
                self._set_textbox(self.conn_box, "\n".join(lines))
            else:
                self._set_textbox(
                    self.conn_box,
                    tr("No active TCP/UDP connections.", "Aktif TCP/UDP ağ bağlantısı bulunmuyor."),
                )
        else:
            configure_changed(self.children_header, text=tr("CHILD PROCESSES", "ALT SÜREÇLER"))
            configure_changed(self.conn_header, text=tr("NETWORK CONNECTIONS", "AĞ BAĞLANTILARI"))
            self._set_textbox(self.children_box, tr("Loading…", "Yükleniyor…"))
            self._set_textbox(self.conn_box, tr("Loading…", "Yükleniyor…"))
            configure_changed(self._info_labels["parent"], text=tr("Loading...", "Yükleniyor..."))
            configure_changed(self._info_labels["io"], text=tr("Loading...", "Yükleniyor..."))

        self._set_textbox(
            self.insp_cmd_box,
            f"{rec.name}   ·   {rec.display_name}{tr('  (arguments hidden)', '  (argümanlar gizli)')}",
        )

    @staticmethod
    def _set_textbox(box: ctk.CTkTextbox, content: str) -> None:
        if getattr(box, "_last_content", None) == content:
            return
        box._last_content = content
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("1.0", content)
        box.configure(state="disabled")

    def _push_event(self, kind: str, message: str) -> None:
        self._event_log.appendleft(
            LifecycleEvent(
                timestamp=datetime.now().strftime("%H:%M:%S"),
                kind=kind,
                message=message,
            )
        )
        self._render_event_log()

    def _render_event_log(self) -> None:
        icons = {"start": "🟢", "exit": "🔴", "action": "🔵", "error": "⚠"}
        lines = [f"[{ev.timestamp}] {icons.get(ev.kind, '•')} {ev.message}" for ev in self._event_log]
        self._set_textbox(
            self.log_box, "\n".join(lines) if lines else tr("No events yet.", "Henüz olay kaydı yok.")
        )

    def _clear_event_log(self) -> None:
        self._event_log.clear()
        self._render_event_log()

    # -------------------------------------------------------------------------
    # KULLANICI ETKİLEŞİMLERİ & SÜREÇ KOMUTLARI
    # -------------------------------------------------------------------------

    def _show_toast(self, message: str, *, level: str = "info") -> None:
        colors = {
            "info": THEME["blue"],
            "success": THEME["green"],
            "warning": THEME["yellow"],
            "error": THEME["red"],
        }
        self.toast_lbl.configure(text=message, text_color=colors.get(level, THEME["text"]))
        self.toast_lbl.place(relx=0.50, rely=1, y=-70, anchor="s")
        self.toast_lbl.lift()
        if self._toast_timer_id is not None:
            try:
                self.after_cancel(self._toast_timer_id)
            except tk.TclError:
                pass
        self._toast_timer_id = self.after(4500, self.toast_lbl.place_forget)

    def _manual_refresh(self) -> None:
        self._show_toast(tr("Refreshing processes...", "Süreç listesi yenileniyor..."), level="info")
        self._trigger_scan()

    def _on_auto_refresh_toggle(self) -> None:
        active = self._auto_refresh_var.get()
        self.settings.auto_refresh = active
        if active:
            self.live_pill.configure(
                text=tr("●  LIVE", "●  CANLI"), text_color=THEME["green"], fg_color=THEME["green_dim"]
            )
            self._trigger_scan()
        else:
            self.live_pill.configure(
                text=tr("●  MANUAL", "●  MANUEL"),
                text_color=THEME["yellow"],
                fg_color=THEME["yellow_dim"],
            )
            if self._scan_timer_id is not None:
                try:
                    self.after_cancel(self._scan_timer_id)
                except tk.TclError:
                    pass
                self._scan_timer_id = None

    def _on_interval_change(self, label: str) -> None:
        ms = REFRESH_OPTIONS.get(label, 2000)
        self.settings.refresh_interval_ms = ms
        if self._auto_refresh_var.get():
            self._trigger_scan()

    def _on_category_change(self, value: str) -> None:
        self._category_filter = value
        self.tree.top = 0
        self._refresh_table_view()

    def _on_hide_launchers_toggle(self) -> None:
        self.settings.hide_launchers = self._hide_launchers_var.get()
        if self._latest_snapshot:
            self._apply_snapshot(self._latest_snapshot, replay=True)

    def _toggle_inspector(self) -> None:
        self._inspector_visible = not self._inspector_visible
        self.settings.show_inspector = self._inspector_visible
        if self._inspector_visible:
            self.inspector_card.grid(row=0, column=1, sticky="ns", padx=(10, 0))
            self.inspector_toggle_btn.configure(fg_color=THEME["blue_dim"])
            self._refresh_inspector(self._latest_snapshot.detail if self._latest_snapshot else None)
            self._request_inspection()
        else:
            self.inspector_card.grid_forget()
            self.inspector_toggle_btn.configure(fg_color=THEME["bg_panel"])

    def _on_search_change(self, _event: Any = None) -> None:
        new_q = self.search_entry.get()
        if new_q != self._search_query:
            self._search_query = new_q
            self.tree.top = 0
            self._refresh_table_view()

    def _clear_search(self) -> None:
        self.search_entry.delete(0, "end")
        self._search_query = ""
        self._refresh_table_view()
        self.search_entry.focus_set()

    def _reset_filters(self) -> None:
        self.groups.set(tr("All groups", "Tüm gruplar"))
        self.search_entry.delete(0, "end")
        self._search_query = ""
        self._category_filter = tr("All", "Tümü")
        self.filter_segment.set(tr("All", "Tümü"))
        self._refresh_table_view()

    def _focus_search(self, _event: Any = None) -> str:
        self.search_entry.focus_set()
        self.search_entry.select_range(0, "end")
        return "break"

    def _on_right_click(self, event: tk.Event) -> None:
        row_id = self.tree.identify_row(event.y)
        if not row_id:
            return
        if row_id not in self.tree.selection():
            self.tree.selection_set(row_id)
        try:
            self.context_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.context_menu.grab_release()

    def _on_double_click(self, _event: Any = None) -> None:
        if not self._inspector_visible:
            self._toggle_inspector()
        self.inspector_tabs.set(tr("General", "Genel"))

    def _on_delete_key(self, _event: Any = None) -> None:
        if self.focus_get() == self.search_entry._entry:
            return
        if self._selected_pids():
            self._kill_selected(force=False, kill_tree=False)

    def _on_shift_delete_key(self, _event: Any = None) -> None:
        if self.focus_get() == self.search_entry._entry:
            return
        if self._selected_pids():
            self._kill_selected(force=True, kill_tree=True)

    def _on_ctrl_c(self, _event: Any = None) -> None:
        # Metin girişi/textbox odaktaysa varsayılan kopyalamayı bozma
        focused = self.focus_get()
        if isinstance(focused, (tk.Entry, tk.Text)):
            return
        if self._selected_pids():
            self._copy_selected_command()

    # ---- Süreç İşlem Çağrıları (Asenkron) ----

    def _kill_selected(self, *, force: bool, kill_tree: bool) -> None:
        pids = self._selected_pids()
        if not pids:
            return
        recs = [self._records_by_pid[p] for p in pids if p in self._records_by_pid]
        items = [f"{r.display_name}  (PID: {r.pid} • {format_bytes(r.tree_ram)})" for r in recs]

        title = (
            tr("Force quit process", "Süreci Zorla Sonlandır")
            if force
            else tr("End process", "Süreci Sonlandır")
        )
        msg = (
            f"{tr('Selected ', 'Seçili ')}{len(recs)}{tr(' Python processes will be stopped. Continue?', ' Python süreci sonlandırılacak. Devam etmek istiyor musunuz?')}"
            if len(recs) > 1
            else tr(
                "End the selected Python process?",
                "Seçili Python sürecini sonlandırmak istediğinize emin misiniz?",
            )
        )
        dlg = ConfirmDialog(
            self,
            title=title,
            message=msg,
            items=items,
            confirm_text=tr("Force quit", "Zorla Kapat") if force else tr("End process", "Süreci Kapat"),
            danger=True,
            show_tree_option=True,
            default_tree=kill_tree,
        )
        self.wait_window(dlg)
        if not dlg.confirmed:
            return

        use_tree = dlg.kill_tree_var.get()
        self._show_toast(tr("Stopping processes...", "Süreç(ler) kapatılıyor..."), level="warning")

        def worker() -> None:
            self.fleet.intentional_stop(recs, use_tree)
            gone, errors = self.engine.terminate_processes(
                pids, force=force, kill_tree=use_tree, expected={r.pid: r.create_time for r in recs}
            )
            if errors:
                self._result_queue.put(
                    (
                        "action_done",
                        (
                            False,
                            f"{gone}{tr(' processes stopped. Errors: ', ' süreç kapatıldı; Hata: ')}{errors[0]}",
                        ),
                    )
                )
            else:
                self._result_queue.put(
                    (
                        "action_done",
                        (
                            True,
                            f"{gone}{tr(' processes stopped successfully.', ' süreç başarıyla sonlandırıldı.')}",
                        ),
                    )
                )

        self._supervisor.submit(worker)

    def _kill_all_filtered(self) -> None:
        recs = list(self._filtered_records)
        if not recs:
            return
        items = [f"{r.display_name}  (PID: {r.pid} • {format_bytes(r.tree_ram)})" for r in recs]
        dlg = ConfirmDialog(
            self,
            title=tr("End all listed processes", "Listedeki Tüm Süreçleri Kapat"),
            message=(
                f"{tr('All ', 'Şu an tabloda listelenen ')}{len(recs)}{tr(' listed Python processes will stop. Unsaved work may be lost!', ' Python sürecinin TAMAMI sonlandırılacak. Kaydedilmemiş veriler kaybolabilir!')}"
            ),
            items=items,
            confirm_text=f"{tr('End all (', 'Tümünü Kapat (')}{len(recs)})",
            danger=True,
            show_tree_option=True,
            default_tree=True,
        )
        self.wait_window(dlg)
        if not dlg.confirmed:
            return

        pids = [r.pid for r in recs]
        use_tree = dlg.kill_tree_var.get()
        self._show_toast(
            f"{len(pids)}{tr(' processes stopping...', ' süreç sonlandırılıyor...')}", level="warning"
        )

        def worker() -> None:
            self.fleet.intentional_stop(recs, use_tree)
            gone, errors = self.engine.terminate_processes(
                pids, force=False, kill_tree=use_tree, expected={r.pid: r.create_time for r in recs}
            )
            if errors:
                self._result_queue.put(
                    (
                        "action_done",
                        (
                            False,
                            f"{gone}{tr(' processes stopped. Errors: ', ' süreç kapatıldı; Hata: ')}{errors[0]}",
                        ),
                    )
                )
            else:
                self._result_queue.put(
                    (
                        "action_done",
                        (
                            True,
                            f"{tr('Total ', 'Toplam ')}{gone}{tr(' processes stopped successfully.', ' süreç başarıyla sonlandırıldı.')}",
                        ),
                    )
                )

        self._supervisor.submit(worker)

    def _restart_selected(self) -> None:
        pids = self._selected_pids()
        if len(pids) != 1:
            return
        rec = self._records_by_pid.get(pids[0])
        if not rec:
            return

        dlg = ConfirmDialog(
            self,
            title=tr("Restart bot", "Botu Yeniden Başlat"),
            message=tr(
                "This process will restart with the same command and working directory:",
                "Süreç kapatılıp aynı komut satırı ve çalışma diziniyle yeniden başlatılacak:",
            ),
            items=[f"{rec.display_name} (PID: {rec.pid})"],
            confirm_text=tr("Restart", "Yeniden başlat"),
            danger=False,
        )
        self.wait_window(dlg)
        if not dlg.confirmed:
            return

        profile = self.fleet.index.get(path_key(rec.script_path))
        if (
            profile
            and (managed := self.fleet.state.get(profile.uid, (None,) * 4)[3])
            and managed in (rec.pid, rec.ppid)
        ):
            self.fleet_action("restart", profile.uid)
            return
        self._show_toast(
            f"""'{rec.display_name}{tr("' restarting...", "' yeniden başlatılıyor...")}""", level="info"
        )
        self._executor.submit(
            lambda: self._result_queue.put(("action_done", self.engine.restart_process(rec)))
        )

    def _toggle_pause_selected(self) -> None:
        pids = self._selected_pids()
        if not pids:
            return
        pid = pids[0]
        if pid not in self._records_by_pid:
            return
        expected = self._records_by_pid[pid].create_time
        self._executor.submit(
            lambda: self._result_queue.put(("action_done", self.engine.toggle_suspend(pid, expected)))
        )

    def _set_selected_priority(self, priority_class: int) -> None:
        pids = self._selected_pids()
        if not pids:
            return
        pid = pids[0]
        if pid not in self._records_by_pid:
            return
        expected = self._records_by_pid[pid].create_time
        self._executor.submit(
            lambda: self._result_queue.put(
                ("action_done", self.engine.set_priority(pid, priority_class, expected))
            )
        )

    def _open_selected_location(self) -> None:
        pids = self._selected_pids()
        if not pids:
            return
        rec = self._records_by_pid.get(pids[0])
        if not rec:
            return
        ok, msg = self.engine.open_location(rec.script_path, rec.cwd)
        self._show_toast(msg, level="success" if ok else "warning")

    def _copy_selected_command(self) -> None:
        pids = self._selected_pids()
        if not pids:
            return
        if not messagebox.askyesno(
            tr("Copy command", "Komutu kopyala"),
            tr(
                "The command may contain passwords or keys. Copy the full command to the clipboard?",
                "Komut satırı parola veya anahtar içerebilir. Tam komut panoya kopyalansın mı?",
            ),
            parent=self,
            default=messagebox.NO,
        ):
            return
        lines = [self._records_by_pid[p].cmdline_str for p in pids if p in self._records_by_pid]
        if not lines:
            return
        self.clipboard_clear()
        self.clipboard_append("\n".join(lines))
        self._show_toast(tr("Command copied.", "Komut satırı panoya kopyalandı."), level="success")

    def _copy_selected_pid(self) -> None:
        pids = self._selected_pids()
        if not pids:
            return
        text = ", ".join(str(p) for p in pids)
        self.clipboard_clear()
        self.clipboard_append(text)
        self._show_toast(f"{tr('PID copied: ', 'PID panoya kopyalandı: ')}{text}", level="success")

    def _open_launch_dialog(self) -> None:
        def handle_launch(
            script_path: str, args: str, cwd: str, background: bool, python_exe: str
        ) -> None:
            self.settings.remember_script(script_path, args, cwd, background, python_exe)
            self._show_toast(
                f"""'{os.path.basename(script_path)}{tr("' starting...", "' başlatılıyor...")}""",
                level="info",
            )
            self._executor.submit(
                lambda: self._result_queue.put(
                    (
                        "action_done",
                        self.engine.launch_script(
                            script_path,
                            args,
                            cwd,
                            background=background,
                            python_exe=python_exe,
                        ),
                    )
                )
            )

        LaunchBotDialog(self, self.settings.recent_scripts, handle_launch)

    def _export_snapshot(self) -> None:
        if not self._filtered_records:
            self._show_toast(
                tr("No processes to export.", "Dışa aktarılacak süreç bulunamadı."), level="warning"
            )
            return
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = filedialog.asksaveasfilename(
            parent=self,
            title=tr("Export process list", "Süreç Listesini Dışa Aktar"),
            initialfile=f"pyreader_surecler_{stamp}.csv",
            defaultextension=".csv",
            filetypes=[
                (tr("CSV file", "CSV Dosyası"), "*.csv"),
                (tr("JSON file", "JSON Dosyası"), "*.json"),
            ],
        )
        if not path:
            return
        try:
            rows = [public_row(r) for r in self._filtered_records]
            if path.lower().endswith(".json"):
                Path(path).write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
            else:
                with open(path, "w", newline="", encoding="utf-8-sig") as fp:
                    writer = csv.DictWriter(fp, fieldnames=list(rows[0].keys()))
                    writer.writeheader()
                    writer.writerows(rows)
            self._show_toast(
                f"{tr('Exported: ', 'Dışa aktarıldı: ')}{os.path.basename(path)}", level="success"
            )
            self._push_event("action", tr("List exported.", "Liste dışa aktarıldı."))
        except Exception as exc:
            self._show_toast(f"{tr('Export failed: ', 'Dışa aktarma hatası: ')}{exc}", level="error")

    # -------------------------------------------------------------------------
    # KAPANIŞ
    # -------------------------------------------------------------------------

    def _finish_close(self) -> None:
        if self._closing:
            return
        self._closing = True
        self.fleet.closing = True
        self._supervisor.shutdown(wait=False, cancel_futures=True)
        try:
            self.tray.close()
        except Exception:
            pass
        self.player.close()
        if self._scan_timer_id is not None:
            try:
                self.after_cancel(self._scan_timer_id)
            except tk.TclError:
                pass
        try:
            if self.state() == "normal":
                self.settings.geometry = self.geometry()
            self.settings.save()
        except Exception:
            pass
        try:
            self._executor.shutdown(wait=False, cancel_futures=True)
        except Exception:
            pass
        self.destroy()
        restore_priority(self._priority)
        if self._gc_enabled:
            gc.collect()
            gc.enable()


# =============================================================================
# GİRİŞ NOKTASI
# =============================================================================


def _enable_windows_dpi_and_appid() -> None:
    if not IS_WINDOWS:
        return
    try:
        # Ask for physical dimensions before Tk reads and caches the screen size.
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        pass
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PyReader.BotManager.4")
    except Exception:
        pass


def main() -> None:
    _enable_windows_dpi_and_appid()
    if IS_WINDOWS:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        mutex = kernel.CreateMutexW
        mutex.argtypes = (ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p)
        mutex.restype = ctypes.c_void_p
        handle = mutex(None, False, r"Local\PyReader.BotManager.4")
        if not handle or ctypes.get_last_error() == 183:
            ctypes.windll.user32.MessageBoxW(
                None,
                tr(
                    "PyReader may already be running. Check the notification area.",
                    "PyReader zaten açık olabilir. Bildirim alanını kontrol edin.",
                ),
                "PyReader",
                64,
            )
            return
    app = PyReaderApp()
    app.mainloop()


if __name__ == "__main__":
    main()
