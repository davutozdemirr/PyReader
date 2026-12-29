"""Run from the repository root with python -m unittest discover -s tests -v."""

import json
import os
import sys
import tempfile
import time
import unittest
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "client"))
import PyReader as app
from fleet import Fleet, Gate, Profile, clean, due, public_row
from telemetry import MB, History, owner_map


class TemporaryCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.directory = Path(folder.name)
        self.script = self.directory / "örnek.py"
        self.script.write_text("pass\n", encoding="utf-8")
        self.profile = Profile(str(self.script), name="Orbit", group="İşçiler", python=sys.executable)


class PrivacyTests(TemporaryCase):
    def test_command_labels(self):
        for cmd in (["python", "-c", "private"], ["python", "-m", "example", "private"]):
            name, _, _ = app.parse_python_command(cmd, "", "python.exe")
            self.assertNotIn("private", name)

    def test_console(self):
        for text in (
            "access_token=private",
            "Authorization: Bearer private",
            "password: private",
            "https://example.invalid/?data=private",
            '{"api_key": "private"}',
        ):
            self.assertNotIn("private", clean(text))

    def test_settings_migration_drops_args(self):
        cfg = self.directory / "settings.json"
        cfg.write_text(
            json.dumps(
                {"recent_scripts": [{"path": "example.py", "args": "private", "extra": "private"}]}
            )
        )
        with patch.object(app.AppSettings, "_config_path", return_value=cfg):
            settings = app.AppSettings.load()
            settings.remember_script("demo.py", "private", "", False, "")
            self.assertNotIn("private", cfg.read_text())
            self.assertEqual(len(settings.recent_scripts), 2)

    def test_public_row_is_allowlisted(self):
        r = SimpleNamespace(
            display_name="=demo.py",
            category="bot",
            pid=7,
            ppid=4,
            status_label="OK",
            tree_ram=16 * MB,
            tree_cpu=1.2,
            estimated=False,
            billed_children=4,
            uptime_seconds=38,
            script_path="private",
            cmdline_str="private",
            cwd="private",
        )
        row = public_row(r)
        self.assertNotIn("private", json.dumps(row))
        self.assertEqual(row["ad"], "'=demo.py")
        self.assertEqual(row["ram_mb"], 16)


class TelemetryTests(TemporaryCase):
    def test_child_sampler_on_current_process(self):
        import telemetry

        proc = app.psutil.Process()
        created, cpu, mem, estimated = telemetry.child_metrics(proc.pid)
        self.assertAlmostEqual(created, proc.create_time(), delta=0.001)
        self.assertGreaterEqual(cpu, 0)
        self.assertGreater(mem, 0)
        self.assertIsInstance(estimated, bool)

    def test_model_archive_contains_only_expected_frames(self):
        from zipfile import ZipFile

        import motion

        frames = motion.FramePack(app.ART / "models.zip")
        self.addCleanup(frames.close)
        with ZipFile(app.ART / "models.zip") as pack:
            names = {f"{m}/{i}" for m in range(5) for i in range(90 if m == 4 else 360)}
            self.assertEqual(len(pack.infolist()), len(names))
            self.assertSetEqual(set(pack.namelist()), names)
            for name in sorted(names):
                self.assertEqual(frames.read(name), pack.read(name))
            for m, shape in enumerate(motion.SIZES):
                for i in (0, 89 if m == 4 else 359):
                    self.assertEqual(len(motion.pixels(pack, m, i)), shape[0] * shape[1] * 4)

    def test_nearest_owner_cycle_and_exclusion(self):
        snapshot = {i: (parent, 0, "") for i, parent in enumerate([0, 0, 1, 2, 3, 4, 5, 3, 9, 8, 7])}
        self.assertEqual(owner_map(snapshot, {1, 4}, {7}), {1: 1, 2: 1, 3: 1, 4: 4, 5: 4, 6: 4})

    def test_history_rollover_and_per_series_removal(self):
        hist = History(self.directory)
        start = 1_700_000_040
        hist.write(start, {"all": (1.5, 2 * MB)})
        hist.write(start + 1, {"all": (9, 8 * MB), "second": (2, 3 * MB)})
        self.assertEqual(hist.read("all", 60, start)[0][1:], (1.5, 2))
        hist.clear("all")
        self.assertEqual(hist.read("all", 60, start), [])
        self.assertEqual(len(hist.read("second", 60, start)), 1)
        hist.write(start + 1500 * 60, {"all": (2, 9 * MB)})
        self.assertFalse(hist.read("second", 60, start))

    def test_pid_reuse_is_rejected_before_termination(self):
        # Use a mock so this never signals a process.
        with patch.object(app.psutil, "Process") as mock:
            mock.return_value.create_time.return_value = 7.0
            count, errs = app.ProcessEngine.terminate_processes(
                SimpleNamespace(_own_pids=set()), [19], expected={19: 6.0}
            )
            self.assertFalse(count)
            self.assertTrue(errs)
            mock.return_value.terminate.assert_not_called()
            mock.return_value.kill.assert_not_called()


class FleetTests(TemporaryCase):
    def setUp(self):
        super().setUp()
        self.notes = []
        self.gate = Gate(app.parse_python_command, app.is_python_process_name)
        self.fleet = self.create()
        self.fleet.save(self.profile)
        self.uid = self.profile.uid
        self.rt = self.fleet.live[self.uid]
        self.addCleanup(self.cleanup_child)

    def create(self):
        return Fleet(
            self.directory,
            self.gate,
            app.find_project_python,
            app.spawn_external,
            lambda _, msg: self.notes.append(msg),
        )

    def cleanup_child(self):
        proc = self.rt.proc
        if proc and proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)

    def sample(self, cpu=27, ram=32, count=1):
        rows = [
            SimpleNamespace(
                script_path=str(self.script),
                status="running",
                pid=500 + i,
                create_time=10.0,
                tree_cpu=cpu,
                tree_ram=ram * MB,
                is_launcher_stub=False,
            )
            for i in range(count)
        ]
        self.fleet.observe(
            SimpleNamespace(
                timestamp=time.time(), total_cpu_percent=cpu, total_ram_bytes=ram * MB, records=rows
            )
        )

    def test_persistence_validation_and_uniqueness(self):
        self.assertEqual(self.create().profiles[self.uid], self.profile)
        with self.assertRaises(ValueError):
            self.fleet.save(Profile(self.profile.script, name="Other"))
        for fields in [
            dict(start="24:00"),
            dict(start="12:00", stop="12:00"),
            dict(cpu=float("nan")),
            dict(restart="false"),
            dict(recover_stall=True),
            dict(timeout=2),
            dict(ram=-1),
        ]:
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                replace(self.profile, **fields).validate()
        self.fleet.remove(self.uid)
        self.assertTrue(self.script.exists())
        self.assertFalse(self.create().profiles)

    def test_invalid_configuration_is_never_overwritten(self):
        self.fleet.file.write_text("{")
        other = self.create()
        self.assertTrue(other.problem)
        self.assertFalse(other.profiles)
        with self.assertRaises(ValueError):
            other.save(self.profile)
        self.assertEqual(other.file.read_text(), "{")

    def test_alarm_requires_consecutive_samples_and_resets(self):
        self.fleet.save(replace(self.profile, cpu=25, ram=30))
        self.sample()
        self.sample(24.9, 30)
        self.sample()
        self.assertFalse(self.fleet.state[self.uid][6])
        self.sample()
        self.assertEqual(set(self.fleet.state[self.uid][6]), {"CPU", "RAM"})
        n = len(self.notes)
        self.sample()
        self.assertEqual(len(self.notes), n)
        self.sample(3, 6)
        self.assertFalse(self.fleet.state[self.uid][6])
        self.sample(3, 6, 2)
        self.sample(3, 6, 2)
        from language import tr

        self.assertIn(tr("Duplicate", "Kopya"), self.fleet.state[self.uid][6])

    def test_schedule_has_no_catch_up_or_double_execution(self):
        p = replace(self.profile, start="10:00", stop="18:00")
        for hour, minute, action in [
            (9, 59, ""),
            (10, 0, "start"),
            (10, 0, ""),
            (18, 0, "stop"),
            (18, 0, ""),
        ]:
            self.assertEqual(due(p, self.rt, datetime(2026, 1, 1, hour, minute)), action)
        self.assertEqual(due(p, self.rt, datetime(2026, 1, 2, 10, 1)), "")

    def test_retry_limit_reset_and_intentional_stop(self):
        p = replace(self.profile, restart=True)
        for t, delay in [(100, 5), (110, 15), (130, 45), (180, 0), (800, 5)]:
            self.rt.next_try = 0
            self.fleet._retry(p, self.rt, t)
            self.assertEqual(self.rt.next_try, t + delay if delay else 0)
        self.fleet.stop(p.uid)
        self.fleet._retry(p, self.rt, 900)
        self.assertFalse(self.rt.next_try)

    def test_external_bot_is_observed_only(self):
        self.fleet.save(replace(self.profile, restart=True, recover_stall=True, timeout=5, stop="15:45"))
        self.sample()
        with (
            patch.object(self.fleet, "_terminate") as terminate,
            patch.object(self.fleet, "_spawn") as spawn,
        ):
            self.fleet.tick(datetime(2026, 1, 2, 15, 44).timestamp())
            self.assertTrue(self.rt.stale)
            self.fleet.tick(datetime(2026, 1, 2, 15, 45).timestamp())
            self.sample(count=0)
            self.fleet.tick(datetime(2026, 1, 2, 15, 46).timestamp())
            terminate.assert_not_called()
            spawn.assert_not_called()

    def test_stale_file_ignored_and_new_signal_seen(self):
        pulse = self.directory / "pulse"
        pulse.touch()
        os.utime(pulse, (600, 600))
        self.rt.external_pid = 123
        self.rt.started = 800
        p = replace(self.profile, pulse=str(pulse), timeout=30)
        self.fleet._check_health(p, self.rt, 900)
        self.assertTrue(self.rt.stale)
        os.utime(pulse, (901, 901))
        self.fleet._check_health(p, self.rt, 905)
        self.assertEqual(self.rt.success, 901)
        self.assertFalse(self.rt.stale)

    def test_real_scheduled_start_signal_duplicate_and_stop(self):
        self.script.write_text("import time\nprint('PYREADER_OK',flush=True)\ntime.sleep(15)\n")
        p = replace(self.profile, start="11:00", stop="11:02", restart=True)
        self.fleet.save(p)
        when = datetime(2026, 1, 2, 11, 0).timestamp()
        self.fleet.tick(when)
        proc = self.rt.proc
        self.assertIsNotNone(proc)
        deadline = time.monotonic() + 5
        while not self.rt.success and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertTrue(self.rt.success)
        self.assertEqual(self.gate.duplicate(str(self.script)), proc.pid)
        self.assertEqual(app.GATE.duplicate(str(self.script)), proc.pid)
        with self.assertRaises(ValueError):
            self.gate.launch(str(self.script), lambda: self.fail("duplicate"))
        self.fleet.tick(when + 120)
        self.assertIsNotNone(proc.poll())
        self.assertFalse(self.rt.next_try)

    def test_recovery_requires_a_successful_signal(self):
        self.script.write_text("import time\ntime.sleep(15)\n")
        self.fleet.save(replace(self.profile, restart=True, recover_stall=True, timeout=6))
        self.fleet.start(self.uid)
        start = self.rt.started
        self.fleet.tick(start + 7)
        self.assertTrue(self.rt.stale)
        self.assertIsNotNone(self.rt.proc)
        self.rt.success = start + 8
        self.fleet.tick(start + 16)
        self.assertIsNone(self.rt.proc)
        self.assertEqual(self.rt.next_try, start + 21)

    def test_only_failure_exit_triggers_recovery(self):
        self.fleet.save(replace(self.profile, restart=True))
        for code in (0, 3):
            self.script.write_text(f"raise SystemExit({code})\n")
            self.fleet.start(self.uid)
            self.rt.proc.wait(timeout=5)
            self.fleet.tick()
            self.assertEqual(bool(self.rt.next_try), bool(code))
