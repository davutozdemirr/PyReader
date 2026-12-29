"""Build the optional Win64 player locally. No binary is downloaded at runtime."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

from prepare_assets import prepare

ROOT = Path(__file__).resolve().parent


def build(*, staged=False):
    if sys.platform != "win32" or sys.maxsize <= 2**32:
        raise SystemExit("The native player needs 64-bit Python on Windows.")
    prepare()
    compiler = shutil.which("zig")
    cmd = [compiler] if compiler else [sys.executable, "-m", "ziglang"]
    output = ROOT / "build" / "player"
    output.mkdir(exist_ok=True, parents=True)
    dll = output / "pyreader_frames.dll"
    # The compiler writes an import library alongside the DLL. Keep that in build/.
    subprocess.run(
        [
            *cmd,
            "cc",
            "-std=c11",
            "-shared",
            "-O3",
            "-s",
            "-Wall",
            "-Wextra",
            str(ROOT / "native" / "player.c"),
            "-o",
            str(dll),
            "-luser32",
            "-lgdi32",
        ],
        cwd=output,
        check=True,
    )
    if not staged:
        os.replace(dll, ROOT / "client" / dll.name)


if __name__ == "__main__":
    build()
