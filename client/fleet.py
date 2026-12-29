"""Local bot profiles. Only a child started by this session can be supervised."""

from __future__ import annotations

import json
import math
import os
import re
import secrets
import subprocess
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

import psutil
from language import tr
from telemetry import MB, History


def path_key(value):
    return os.path.normcase(os.path.abspath(value)) if value else ""


def identity(value):
    return path_key(os.path.realpath(value)) if value else ""


def clean(text: str) -> str:
    """Best-effort display filter. Raw console data is never written to disk."""
    text = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", text)
    text = re.sub(r"(?i)(?:https?|ftp)://[^\s]+", "[adres]", text)
    text = re.sub(r"(?i)\b(?:bearer|basic)\s+\S+", "[gizli]", text)
    text = re.sub(
        r"""(?i)([a-z0-9_-]*(?:token|secret|passw(?:or)?d|parola|şifre|api[_-]?key|cookie|authorization|sessionid|credential)[a-z0-9_-]*["']?\s*(?:[:=]\s*|\s+)).+$""",
        r"\1[gizli]",
        text,
    )
    text = re.sub(r"(?i)\b[\w.+-]+@[\w.-]+\.\w+\b", "[e-posta]", text)
    text = re.sub(r"(?i)[a-z]:[\\/]users[\\/][^\\/]+", "~", text)
    text = re.sub(r"(?<!\w)[A-Za-z0-9_-]{32,}(?!\w)", "[gizli]", text)
    return text[:420]


def public_row(rec):
    # Export a small allowlist. No args, full paths, profile labels or terminal output.
    name = (
        Path(rec.display_name).name
        if rec.category == "bot"
        else (tr("Module", "Modül") if rec.category == "module" else "Python")
    )
    if name.lstrip().startswith(("=", "+", "-", "@")):
        name = "'" + name
    return dict(
        pid=rec.pid,
        ppid=rec.ppid,
        durum=rec.status_label,
        ad=clean(name),
        kategori=rec.category,
        cpu_yuzde=rec.tree_cpu,
        ram_mb=round(rec.tree_ram / MB, 2),
        yaklasik=rec.estimated,
        dahil_alt_surec=rec.billed_children,
        sure_sn=int(rec.uptime_seconds),
    )


def atomic_save(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
    os.replace(tmp, path)


@dataclass(frozen=True)
class Profile:
    script: str
    name: str = ""
    group: str = tr("General", "Genel")
    python: str = ""
    cwd: str = ""
    cpu: float = 0
    ram: int = 0
    timeout: int = 0
    pulse: str = ""
    restart: bool = False
    recover_stall: bool = False
    start: str = ""
    stop: str = ""
    uid: str = field(default_factory=lambda: secrets.token_hex(12))

    def validate(self, files=True):
        if type(self.restart) is not bool or type(self.recover_stall) is not bool:
            raise ValueError(tr("Invalid automation setting.", "Geçersiz otomasyon ayarı."))
        if not all(
            isinstance(v, str)
            for v in (
                self.name,
                self.group,
                self.script,
                self.python,
                self.cwd,
                self.pulse,
                self.uid,
                self.start,
                self.stop,
            )
        ):
            raise ValueError(tr("Invalid profile field.", "Geçersiz profil alanı."))
        if any(v and not Path(v).is_absolute() for v in (self.python, self.cwd, self.pulse)):
            raise ValueError(
                tr(
                    "Select absolute paths for files and folders.",
                    "Dosya ve klasörler için tam yol seçin.",
                )
            )
        if not self.name.strip() or len(self.name) > 48:
            raise ValueError(
                tr("Bot names must contain 1–48 characters.", "Bot adı 1–48 karakter olmalı.")
            )
        if not self.group.strip() or len(self.group) > 32 or self.group in ("All groups", "Tüm gruplar"):
            raise ValueError(
                tr("Enter a group name with 1–32 characters.", "1–32 karakterlik bir grup adı yazın.")
            )
        if not re.fullmatch(r"[0-9a-f]{24}", self.uid):
            raise ValueError(tr("Invalid profile ID.", "Profil kimliği geçersiz."))
        if not Path(self.script).is_absolute() or Path(self.script).suffix.lower() not in (".py", ".pyw"):
            raise ValueError(tr("Select a .py or .pyw file.", "Bir .py veya .pyw dosyası seçin."))
        if files:
            if not Path(self.script).is_file():
                raise ValueError(tr("Script not found.", "Betik bulunamadı."))
            if self.cwd and not Path(self.cwd).is_dir():
                raise ValueError(tr("Working directory not found.", "Çalışma klasörü bulunamadı."))
            if self.python and not Path(self.python).is_file():
                raise ValueError(tr("Interpreter not found.", "Yorumlayıcı bulunamadı."))
        if not 0 <= self.cpu <= 100 or not math.isfinite(self.cpu) or not 0 <= self.ram <= 10**8:
            raise ValueError(
                tr(
                    "Use 0–100 for CPU and a positive MB value or 0 for RAM.",
                    "CPU 0–100 arasında, RAM ise pozitif MB veya 0 olmalı.",
                )
            )
        if self.timeout != 0 and not 5 <= self.timeout <= 86400:
            raise ValueError(
                tr(
                    "Enter a heartbeat timeout of 5–86400 seconds or 0.",
                    "Sinyal süresi 5–86400 saniye veya 0 olmalı.",
                )
            )
        if self.recover_stall and not (self.restart and self.timeout):
            raise ValueError(
                tr(
                    "Enable recovery and enter a timeout to restart a stalled bot.",
                    "Yanıtsız botu yeniden başlatmak için kurtarmayı açın ve bir sinyal süresi yazın.",
                )
            )
        for value in (self.start, self.stop):
            if value and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
                raise ValueError(
                    tr("Use 24-hour time (09:30).", "Saatleri 24 saat biçiminde yazın (09:30).")
                )
        if self.stop and self.start == self.stop:
            raise ValueError(
                tr("Start and stop times must differ.", "Başlama ve durma saati farklı olmalı.")
            )


class Gate:
    """Serialize launches and check live OS processes, even between periodic scans."""

    def __init__(self, parse, is_python, snapshot=None):
        self.snapshot = snapshot
        self.parse = parse
        self.is_python = is_python
        self.lock = threading.RLock()
        self.pending = {}

    def duplicate(self, script, exclude=None):
        with self.lock:
            return self._find(script, exclude)

    def _find(self, script, exclude):
        target = identity(script)
        self.pending = {k: p for k, p in self.pending.items() if p.poll() is None}
        proc = self.pending.get(target)
        if proc and proc.pid != exclude:
            return proc.pid
        # Toolhelp filters by executable name without opening every process.
        table = self.snapshot() if self.snapshot else {}
        candidates = (
            ((pid, data[2]) for pid, data in table.items())
            if table
            else ((proc.pid, proc.info.get("name") or "") for proc in psutil.process_iter(["name"]))
        )
        for pid, name in candidates:
            if pid == exclude or not self.is_python(name):
                continue
            try:
                other = psutil.Process(pid)
                cmd = other.cmdline()
                if len(cmd) < 2:
                    continue
                cwd = other.cwd() if not os.path.isabs(cmd[1]) else ""
                _, kind, filename = self.parse(cmd, cwd, name)
                if kind == "bot" and identity(filename) == target:
                    return other.pid
            except (psutil.Error, OSError, ValueError):
                continue
        return None

    def launch(self, script, callback):
        with self.lock:
            pid = self.duplicate(script)
            if pid:
                raise ValueError(
                    f"{tr('Script already running (PID ', 'Aynı betik zaten çalışıyor (PID ')}{pid})."
                )
            proc = callback()
            self.pending[identity(script)] = proc
            return proc


@dataclass
class Runtime:
    proc: subprocess.Popen | None = None
    birth: float = 0
    started: float = 0
    success: float = 0
    next_try: float = 0
    attempts: deque = field(default_factory=deque)

    was_managed: bool = False
    intentional: bool = False
    status: str = tr("Ready", "Hazır")
    lines: deque = field(default_factory=lambda: deque(maxlen=300))
    alarms: dict = field(default_factory=dict)
    last_actions: dict = field(default_factory=dict)
    external_pid: int = 0
    stale: bool = False
    paused: bool = False
    seq: int = 0


def due(profile, runtime, local):
    """Never catch up on old start/stop slots. Stop wins over a retry."""
    stamp = local.strftime("%Y-%m-%d %H:%M")
    for action, value in (("stop", profile.stop), ("start", profile.start)):
        if value and stamp.endswith(value) and runtime.last_actions.get(action) != stamp:
            runtime.last_actions[action] = stamp
            return action
    return ""


class Fleet:
    """Mutating calls are serialized on a dedicated worker. Readers get snapshots."""

    DELAYS = (5, 15, 45)

    def __init__(self, folder, gate, interpreter, spawn, notify):
        self.folder = folder
        self.history = History(folder)
        self.file = folder / "profiles.json"
        self.gate = gate
        self.interpreter = interpreter
        self.spawn = spawn
        self.notify = notify
        self.profiles = {}
        self.live = {}
        self.index = {}
        self.state = {}
        self.closing = False
        self.failed_history = False
        self.problem = ""
        self._load()

    def _load(self):
        if not self.file.exists():
            return
        try:
            loaded = json.loads(self.file.read_text(encoding="utf8"))
            profiles = [Profile(**entry) for entry in loaded]
            for profile in profiles:
                profile.validate(files=False)
            if len({identity(p.script) for p in profiles}) != len(profiles) or len(
                {p.uid for p in profiles}
            ) != len(profiles):
                raise ValueError(tr("Multiple entries", "Birden fazla kayıt"))
            self.profiles = {p.uid: p for p in profiles}
            self.live = {p.uid: Runtime() for p in profiles}
            self._publish()
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self.problem = tr(
                "Cannot read local profiles. Automation stopped. Check profiles.json.",
                "Yerel profil dosyası okunamadı. Otomasyon durduruldu. profiles.json dosyasını kontrol edin.",
            )
            self.note(self.problem, "error")

    def _publish(self):
        self.index = {path_key(p.script): p for p in self.profiles.values()}
        self.state = {
            uid: (
                rt.status,
                rt.success,
                rt.next_try,
                rt.proc.pid if rt.proc else 0,
                rt.external_pid,
                rt.stale,
                tuple(k for k, v in rt.alarms.items() if v >= 2),
            )
            for uid, rt in self.live.items()
        }

    def _write(self, profiles):
        if self.problem:
            raise ValueError(self.problem)
        atomic_save(self.file, [asdict(p) for p in profiles.values()])

    def save(self, p):
        p.validate()
        if any(
            identity(x.script) == identity(p.script) and x.uid != p.uid for x in self.profiles.values()
        ):
            raise ValueError(
                tr("This script already has a profile.", "Bu betik zaten bir profile bağlı.")
            )
        if p.uid in self.profiles and identity(self.profiles[p.uid].script) != identity(p.script):
            raise ValueError(
                tr(
                    "Add a new profile for a different script.",
                    "Farklı bir betik için yeni profil ekleyin.",
                )
            )
        updated = {**self.profiles, p.uid: p}
        self._write(updated)
        self.profiles = updated
        rt = self.live.setdefault(p.uid, Runtime())
        if not p.restart and rt.next_try:
            rt.next_try = 0
            rt.status = tr("Recovery disabled", "Kurtarma kapalı")
        rt.alarms.clear()
        self._publish()
        self.note(tr("Profile saved.", "Profil kaydedildi."), "success")

    def remove(self, uid):
        if self.live[uid].proc:
            raise ValueError(tr("Stop this profile first.", "Önce bu profili durdurun."))
        updated = {k: p for k, p in self.profiles.items() if k != uid}
        self._write(updated)
        self.profiles = updated
        self.live.pop(uid, None)
        self._publish()
        self.history.clear(uid)
        self.note(
            tr("Profile and resource history removed.", "Profil ve kaynak geçmişi kaldırıldı."), "success"
        )

    def note(self, msg, level="info"):
        self.notify("notice", (level, clean(msg)))

    def _line(self, rt, label, text):
        rt.seq += 1
        rt.lines.append((rt.seq, time.strftime("%H:%M:%S"), label, clean(text)))

    def _consume(self, rt, proc, stream, label):
        try:
            with stream:
                while True:
                    raw = stream.readline(4096)
                    if not raw:
                        break
                    if rt.proc is not None and rt.proc is not proc:
                        continue
                    if len(raw) > 1024:
                        while raw and not raw.endswith(b"\n"):
                            raw = stream.readline(4096)
                        self._line(rt, label, tr("[Long line hidden]", "[Uzun satır gizlendi]"))
                        continue
                    text = raw.decode("utf8", "replace").rstrip("\n\r")
                    if label == "OUT" and text.strip() == "PYREADER_OK":
                        rt.success = time.time()
                        continue
                    if text:
                        self._line(rt, label, text)
        except (ValueError, OSError):
            pass

    def _spawn(self, p, rt):
        if self.closing:
            return
        p.validate()
        py = p.python or self.interpreter(p.script, False)
        if not py or not os.path.isfile(py):
            raise ValueError(tr("Select a Python interpreter.", "Python yorumlayıcısı seçin."))
        if not re.fullmatch(r"python(?:w)?(?:\d+(?:\.\d+)*)?(?:\.exe)?", Path(py).name.lower()):
            raise ValueError(tr("Choose a Python interpreter.", "Bir Python yorumlayıcısı seçin."))
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUNBUFFERED"] = "1"
        proc = self.gate.launch(
            p.script,
            lambda: self.spawn(
                [py, "-u", p.script],
                cwd=p.cwd or str(Path(p.script).parent),
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ),
        )
        rt.proc = proc
        try:
            rt.birth = psutil.Process(proc.pid).create_time()
        except psutil.Error:
            rt.birth = 0
        rt.started = time.time()
        rt.success = rt.next_try = 0
        rt.stale = rt.intentional = rt.paused = False
        rt.was_managed = True
        rt.external_pid = 0
        rt.status = tr("Started", "Başlatıldı")
        rt.alarms.clear()
        self._line(rt, "SYS", f"{tr('Started · PID ', 'Başlatıldı · PID ')}{proc.pid}")
        for stream, tag in ((proc.stdout, "OUT"), (proc.stderr, "ERR")):
            threading.Thread(target=self._consume, args=(rt, proc, stream, tag), daemon=True).start()
        self._publish()
        self.note(f"{p.name}{tr(' started.', ' başlatıldı.')}", "success")

    def start(self, uid):
        p, rt = self.profiles[uid], self.live[uid]
        if rt.proc:
            raise ValueError(tr("Profile already running.", "Profil zaten çalışıyor."))
        rt.next_try = 0
        rt.attempts.clear()
        self._spawn(p, rt)

    @staticmethod
    def _terminate(rt):
        proc = rt.proc
        if not proc or proc.poll() is not None:
            return
        # Check the handle and birth time before touching any descendants.
        root = psutil.Process(proc.pid)
        if not rt.birth or abs(root.create_time() - rt.birth) > 0.001:
            raise ValueError(
                tr(
                    "Process identity changed. Action canceled.",
                    "Süreç kimliği değişti. İşlem iptal edildi.",
                )
            )
        children = root.children(recursive=True)
        for child in reversed(children):
            try:
                child.terminate()
            except psutil.NoSuchProcess:
                pass
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=3)

    def stop(self, uid):
        rt = self.live[uid]
        rt.next_try = 0
        rt.intentional = True
        if rt.proc:
            self._terminate(rt)
            rt.proc = None
        elif rt.external_pid:
            raise ValueError(
                tr(
                    "The scheduler cannot control an external process.",
                    "Dışarıdan başlatılan sürece zamanlayıcı müdahale edemez.",
                )
            )
        rt.stale = False
        rt.status = tr("Stopped", "Durduruldu")
        rt.alarms.clear()
        self._line(rt, "SYS", rt.status)
        self._publish()
        self.note(f"{self.profiles[uid].name}{tr(' stopped.', ' durduruldu.')}")

    def restart(self, uid):
        if not self.live[uid].proc:
            raise ValueError(
                tr(
                    "Only bots started by this session can be restarted.",
                    "Yalnızca bu oturumun başlattığı bot yeniden başlatılabilir.",
                )
            )
        self.stop(uid)
        self.start(uid)

    def intentional_stop(self, records, include_tree=False):
        ids = {r.pid: r.create_time for r in records}
        for uid, rt in list(self.live.items()):
            if not rt.proc:
                continue
            if abs(ids.get(rt.proc.pid, -1) - rt.birth) < 0.001 or any(
                r.ppid == rt.proc.pid
                and r.create_time >= rt.birth
                and self.index.get(path_key(r.script_path)) == self.profiles.get(uid)
                for r in records
            ):
                rt.intentional = True
            elif include_tree:
                try:
                    if any(
                        abs(ids.get(a.pid, -1) - a.create_time()) < 0.001
                        for a in psutil.Process(rt.proc.pid).parents()
                    ):
                        rt.intentional = True
                except psutil.Error:
                    pass

    def _retry(self, p, rt, now):
        if not p.restart or rt.intentional or self.closing:
            return
        while rt.attempts and rt.attempts[0] < now - 600:
            rt.attempts.popleft()
        if len(rt.attempts) >= len(self.DELAYS):
            rt.status = tr("Retry limit", "Deneme sınırı")
            self.note(
                f"{p.name}{tr(' reached the limit of 3 attempts in 10 minutes.', ' için 10 dakikada 3 deneme sınırına ulaşıldı.')}",
                "error",
            )
            return
        delay = self.DELAYS[len(rt.attempts)]
        rt.attempts.append(now)
        rt.next_try = now + delay
        rt.status = tr("Retry pending", "Yeniden denenecek")
        self.note(
            f"{p.name} {delay}{tr(' seconds until restart.', ' saniye sonra yeniden başlatılacak.')}",
            "warning",
        )

    def _check_health(self, p, rt, now):
        if not rt.proc and not rt.external_pid:
            return
        if rt.proc and p.recover_stall and p.timeout and now - max(rt.started, rt.success) > p.timeout:
            try:
                proc = psutil.Process(rt.proc.pid)
                paused = proc.status() == psutil.STATUS_STOPPED
                if not paused:
                    paused = any(
                        c.status() == psutil.STATUS_STOPPED
                        for c in proc.children()
                        if c.name().lower().startswith("python")
                    )
                if rt.paused and not paused:
                    rt.started = now
                rt.paused = paused
            except psutil.Error:
                return
        if p.pulse:
            try:
                stamp = os.path.getmtime(p.pulse)
                if rt.started - 0.5 <= stamp <= now:
                    rt.success = max(rt.success, stamp)
            except OSError:
                pass
        if rt.paused:
            rt.status = tr("Paused", "Duraklatıldı")
            rt.stale = False
            return
        if p.timeout and now - max(rt.started, rt.success) > p.timeout:
            if not rt.stale:
                self.note(f"{p.name}{tr(' missed a heartbeat.', ' başarı sinyali gecikti.')}", "warning")
            rt.stale = True
            rt.status = tr("No heartbeat", "Sinyal yok")
            if rt.proc and p.recover_stall and p.restart and rt.success:
                self._terminate(rt)
                rt.proc = None
                self._retry(p, rt, now)
        else:
            rt.stale = False
            rt.status = (
                tr("Healthy", "Sağlıklı")
                if rt.success
                else (
                    tr("Awaiting heartbeat", "Sinyal bekliyor")
                    if p.timeout
                    else tr("Running", "Çalışıyor")
                )
            )

    def _step(self, p, rt, now, local):
        job = due(p, rt, local)
        if job == "stop":
            if rt.proc or rt.next_try:
                self.stop(p.uid)
            return
        if rt.proc:
            code = rt.proc.poll()
            if code is not None:
                rt.proc = None
                rt.status = (
                    tr("Stopped", "Durduruldu")
                    if rt.intentional
                    else tr("Completed", "Tamamlandı")
                    if code == 0
                    else tr("Crashed", "Çöktü")
                )
                self._line(rt, "SYS", f"{rt.status}{tr(' · exit code ', ' · çıkış kodu ')}{code}")
                rt.stale = False
                rt.alarms.clear()
                if not rt.intentional and code:
                    self.note(
                        f"{p.name}{tr(' exited unexpectedly (code ', ' beklenmedik şekilde kapandı (kod ')}{code}).",
                        "error",
                    )
                    self._retry(p, rt, now)
        if not rt.proc and (job == "start" or (rt.next_try and rt.next_try <= now)):
            rt.next_try = 0
            self._spawn(p, rt)
        self._check_health(p, rt, now)

    def tick(self, now=None):
        now = time.time() if now is None else now
        local = datetime.fromtimestamp(now)
        for uid, p in self.profiles.items():
            rt = self.live[uid]
            try:
                self._step(p, rt, now, local)
            except (ValueError, OSError, psutil.Error, subprocess.SubprocessError) as exc:
                rt.next_try = 0
                if rt.status != tr("Action blocked", "İşlem engellendi"):
                    self.note(f"{p.name} · {exc}", "error")
                rt.status = tr("Action blocked", "İşlem engellendi")
        self._publish()

    def observe(self, snap):
        values = {"all": (snap.total_cpu_percent, snap.total_ram_bytes)}
        observed = {}
        for record in snap.records:
            if record.is_launcher_stub:
                continue
            key = path_key(record.script_path)
            p = self.index.get(key)
            if p:
                observed.setdefault(p.uid, []).append(record)
        for uid, p in self.profiles.items():
            rt = self.live[uid]
            rows = observed.get(uid, [])
            if not rows:
                if rt.external_pid:
                    self.note(
                        f"{p.name}{tr(' external process exited.', ' dış süreci kapandı.')}", "warning"
                    )
                    rt.status = tr("Exited", "Sona erdi")
                    rt.external_pid = 0
                    rt.stale = False
                    rt.alarms.clear()
                continue
            if not rt.proc and (not rt.was_managed or rows[0].create_time > rt.started + 0.25):
                if rt.external_pid != rows[0].pid:
                    rt.external_pid = rows[0].pid
                    rt.started = rows[0].create_time
                    rt.next_try = 0
                    rt.success = 0
                    rt.was_managed = False
            paused = all(r.status == "stopped" for r in rows)
            if rt.paused and not paused:
                rt.started = time.time()
            rt.paused = paused
            cpu = sum(r.tree_cpu for r in rows)
            ram = sum(r.tree_ram for r in rows)
            values[uid] = (cpu, ram)
            for key, value, cap in (
                ("CPU", cpu, p.cpu),
                ("RAM", ram / MB, p.ram),
                (tr("Duplicate", "Kopya"), len(rows), 1),
            ):
                steps = rt.alarms.get(key, 0)
                if cap and value > cap:
                    steps = min(3, steps + 1)
                    if steps == 2:
                        unit = {
                            "CPU": "%",
                            "RAM": " MB",
                            tr("Duplicate", "Kopya"): tr(" processes", " süreç"),
                        }[key]
                        self.note(
                            f"{p.name} · {key}{tr(' limit exceeded (', ' sınırı aşıldı (')}{value:.1f}{unit}).",
                            "warning",
                        )
                elif steps < 2 or not cap or value <= cap * 0.95 or key == tr("Duplicate", "Kopya"):
                    steps = 0
                rt.alarms[key] = steps
        self._publish()
        try:
            self.history.write(snap.timestamp, values)
        except (OSError, Exception):
            if not self.failed_history:
                self.failed_history = True
                self.note(tr("Could not save resource history.", "Kaynak geçmişi yazılamadı."), "warning")
