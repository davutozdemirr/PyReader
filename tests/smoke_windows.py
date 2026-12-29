"""Check the actual installed one-file app, with isolated language and profile data."""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psutil
import win32gui
import win32process


def launch(exe, language, expected):
    with tempfile.TemporaryDirectory() as folder:
        if language == "tr":
            data = Path(folder) / "PyReader"
            data.mkdir()
            (data / "language.txt").write_text(language, encoding="ascii")
        with subprocess.Popen([exe], cwd=folder, env=dict(os.environ, LOCALAPPDATA=folder)) as app:
            try:
                end = time.monotonic() + 45
                while time.monotonic() < end and app.poll() is None:
                    pids = {app.pid} | {p.pid for p in psutil.Process(app.pid).children(recursive=True)}
                    windows = []

                    def inspect(hwnd, _):
                        if win32process.GetWindowThreadProcessId(hwnd)[
                            1
                        ] in pids and win32gui.IsWindowVisible(hwnd):
                            if expected in win32gui.GetWindowText(hwnd):
                                windows.append(hwnd)

                    win32gui.EnumWindows(inspect, None)
                    if windows:
                        time.sleep(1)
                        win32gui.PostMessage(windows[0], 16, 0, 0)
                        if app.wait(15) != 0:
                            raise RuntimeError("Unclean shutdown")
                        print("Verified launch and shutdown", language)
                        return
                    time.sleep(0.2)
                raise RuntimeError(f"No PyReader window for {language}")
            finally:
                if app.poll() is None:
                    for child in psutil.Process(app.pid).children(recursive=True):
                        child.terminate()
                    app.terminate()


if __name__ == "__main__":
    path = str(Path(sys.argv[1]).resolve())
    launch(path, "en", "Python Process and Bot Manager")
    launch(path, "tr", "Python Süreç ve Bot Yöneticisi")
