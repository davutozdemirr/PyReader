"""Process-tree sampling and local time series. No command lines are written here."""

from __future__ import annotations

import ctypes
import os
import sqlite3
import time
from dataclasses import replace
from pathlib import Path

import psutil

MB = 1024**2

if os.name == "nt":
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("faults", wintypes.DWORD),
            ("base", ctypes.c_size_t * 9),
            ("resident", ctypes.c_size_t),
            ("shared", ctypes.c_uint64),
        ]

    _kernel = ctypes.WinDLL("kernel32")
    _open = _kernel.OpenProcess
    _open.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    _open.restype = wintypes.HANDLE
    _close = _kernel.CloseHandle
    _close.argtypes = (wintypes.HANDLE,)
    _info = _kernel.K32GetProcessMemoryInfo
    _info.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)

    _times = _kernel.GetProcessTimes
    _times.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(ctypes.c_uint64)] * 4


def _memory(handle):
    data = Counters()
    data.cb = ctypes.sizeof(data)
    data.resident = ctypes.c_size_t(-1).value
    if not _info(handle, ctypes.byref(data), data.cb):
        return None
    rss = data.base[1]
    if data.resident <= rss and (data.resident or not rss):
        return data.resident, False
    return rss, True


def resident(pid: int, rss: int) -> tuple[int, bool]:
    """Private working set if supported. Mark RSS fallbacks in the UI."""
    if os.name == "nt" and pid > 0:
        handle = _open(0x1000, False, pid)
        if handle:
            try:
                return _memory(handle) or (rss, True)
            finally:
                _close(handle)
    return rss, True


def child_metrics(pid):
    """Read creation time, cumulative CPU and memory from one handle on Windows."""
    if os.name == "nt":
        handle = _open(0x1000, False, pid)
        if handle:
            try:
                stamps = [ctypes.c_uint64() for _ in range(4)]
                if _times(handle, *(ctypes.byref(value) for value in stamps)):
                    memory = _memory(handle)
                    if memory is not None:
                        created = (stamps[0].value - 116444736000000000) / 10_000_000
                        cpu = (stamps[2].value + stamps[3].value) / 10_000_000
                        return created, cpu, *memory
            finally:
                _close(handle)
    proc = psutil.Process(pid)
    with proc.oneshot():
        tm = proc.cpu_times()
        return proc.create_time(), tm.user + tm.system, proc.memory_info().rss, True


def owner_map(snapshot, roots, exclude):
    """Assign every accessible PID once, to its nearest visible Python ancestor."""
    found = {pid: pid for pid in roots}
    found.update({pid: None for pid in exclude})
    for pid in snapshot:
        trail = set()
        current = pid
        while current not in found and current in snapshot and current not in trail:
            trail.add(current)
            current = snapshot[current][0]
        for item in trail:
            found[item] = found.get(current)
    return {p: root for p, root in found.items() if root is not None}


class Resources:
    def __init__(self, cpus):
        self.cpus = max(cpus, 1)
        self.previous = {}

    def aggregate(self, records, snapshot, excluded):
        now = time.monotonic()
        roots = {r.pid: r for r in records if not r.is_launcher_stub}
        # Do not bill a supervisor for the child interpreter's launcher.
        skip = set(excluded) | {r.pid for r in records if r.is_launcher_stub}
        owners = owner_map(snapshot, roots, skip)
        data = {r.pid: [r.cpu_percent, *resident(r.pid, r.ram_bytes), 0] for r in roots.values()}
        next_cpu = {}
        for pid, owner in owners.items():
            if owner == pid:
                continue
            row = data[owner]
            try:
                created, usage, mem, approx = child_metrics(pid)
                if created + 0.001 < roots[owner].create_time:
                    row[2] = True
                    continue
                key = (pid, created)
                prev = self.previous.get(key)
                if prev and now > prev[0]:
                    row[0] += max(0.0, (usage - prev[1]) * 100 / (now - prev[0]) / self.cpus)
                next_cpu[key] = (now, usage)
                row[1] += mem
                row[2] |= approx
                row[3] += 1
            except (psutil.Error, OSError):
                row[2] = True
        self.previous = next_cpu
        return [
            replace(
                r,
                tree_cpu=round(min(data[r.pid][0], 100), 1),
                tree_ram=data[r.pid][1],
                estimated=data[r.pid][2],
                billed_children=data[r.pid][3],
            )
            if r.pid in data
            else replace(r, tree_ram=r.ram_bytes, tree_cpu=r.cpu_percent, estimated=True)
            for r in records
        ]


class History:
    """One sample per minute and graph. Only local, anonymous series IDs and numbers."""

    def __init__(self, folder: Path):
        self.path = folder / "metrics.sqlite3"
        self.last = {}
        self.expiry = 0

    def _connect(self):
        self.path.parent.mkdir(exist_ok=True, parents=True)
        db = sqlite3.connect(self.path, timeout=0.25)
        db.execute(
            "CREATE TABLE IF NOT EXISTS points(series TEXT,t INTEGER,cpu REAL,mb REAL,PRIMARY KEY(series,t)) WITHOUT ROWID"
        )
        return db

    def write(self, stamp, values):
        minute = int(stamp // 60)
        rows = [
            (name, minute, cpu, round(ram / MB, 2))
            for name, (cpu, ram) in values.items()
            if self.last.get(name) != minute
        ]
        if not rows:
            return
        db = self._connect()
        try:
            with db:
                db.executemany("INSERT OR REPLACE INTO points VALUES(?,?,?,?)", rows)
                if minute >= self.expiry or minute + 15 < self.expiry:
                    db.execute("DELETE FROM points WHERE t < ?", (minute - 1440,))
                    self.expiry = minute + 15
            for key, _, _, _ in rows:
                self.last[key] = minute
        finally:
            db.close()

    def read(self, series, minutes, stamp=None):
        stop = int((time.time() if stamp is None else stamp) // 60)
        db = self._connect()
        try:
            return db.execute(
                "SELECT t,cpu,mb FROM points WHERE series=? AND t>? AND t<=? ORDER BY t",
                (series, stop - min(1440, minutes), stop),
            ).fetchall()
        finally:
            db.close()

    def clear(self, series=None):
        db = self._connect()
        try:
            with db:
                if series is not None:
                    db.execute("DELETE FROM points WHERE series=?", (series,))
                else:
                    db.execute("DELETE FROM points")
            self.last.clear()
        finally:
            db.close()
