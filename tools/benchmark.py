"""Observe real rendering under existing load. No load generators or saved user profiles."""

import argparse
import math
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "client"))
import PyReader as ui


def measure(seconds):
    ui._enable_windows_dpi_and_appid()
    root = ui.PyReaderApp()
    process = psutil.Process()
    system = []
    start = 0.0

    def sample():
        system.append(
            (
                time.perf_counter(),
                psutil.cpu_percent(),
                psutil.virtual_memory().percent,
                process.memory_info().rss / 2**20,
            )
        )
        root.after(250, sample)

    def start_test():
        nonlocal start
        start = time.perf_counter()
        psutil.cpu_percent()
        root.after(250, sample)
        root.after(seconds * 1000, root.quit)

    try:
        root.after(2000, start_test)
        root.mainloop()
        end = time.perf_counter()
        if root._closing:
            return
        if not root.player.backend:
            raise SystemExit("Native player unavailable. Run python compile_player.py first.")
        if end - start < seconds - 0.1 or not system:
            raise SystemExit("Interrupted run.")
        ring = root.player.backend.presentations()
        frames = [t for t, _, mask in ring if start <= t <= end and mask & 1]
        if len(frames) < 2:
            raise SystemExit("Keep the robot visible throughout the run.")
        gaps = sorted(1000 * (b - a) for a, b in zip(frames, frames[1:]))
        durations = []
        during = 0
        previous = start
        for t, cpu, ram, _ in system:
            if min(cpu, ram) >= 99:
                durations.append(t - previous)
                during += sum(previous < x <= t for x in frames)
            previous = t
        print(
            f"Robot: {len(frames) / (end - start):.2f} FPS, p95 {gaps[math.ceil(0.95 * len(gaps)) - 1]:.2f} ms, max {gaps[-1]:.2f} ms"
        )
        print(f"Mean working set: {statistics.mean(x[3] for x in system):.2f} MiB")
        if durations:
            print(
                f"Samples with CPU and RAM >=99%: {len(durations)}, combined {sum(durations):.2f} s, {during / sum(durations):.2f} FPS"
            )
        else:
            print("No simultaneous CPU and RAM samples at or above 99%.")
    finally:
        if not root._closing:
            root._finish_close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=30, choices=range(5, 121), metavar="5-120")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        os.environ["LOCALAPPDATA"] = folder
        measure(args.seconds)


if __name__ == "__main__":
    main()
