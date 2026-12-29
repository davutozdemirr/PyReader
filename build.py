"""Build the Windows executable with the same Python as the build script."""

import os
from pathlib import Path

from PyInstaller.__main__ import run

from compile_player import build

if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parent)
    import tkinter

    if not Path(tkinter.Tcl().eval("info library")).is_dir():
        raise SystemExit("This Tcl distribution cannot be bundled. Use Python 3.14.5 x64 with Tcl 8.6.")
    build(staged=True)
    run(
        [
            "client/PyReader.py",
            "--name",
            "PyReader",
            "--onefile",
            "--windowed",
            "--noupx",
            "--icon",
            "client/art/PyReader.ico",
            "--version-file",
            "version.txt",
            "--add-binary",
            "build/player/pyreader_frames.dll:.",
            "--add-data",
            "client/art:art",
            "--collect-data",
            "customtkinter",
            "--hidden-import",
            "lz4.block._block",
            "--hidden-import",
            "PIL.PngImagePlugin",
            "--exclude-module",
            "numpy",
            "--exclude-module",
            "scipy",
            "--exclude-module",
            "matplotlib",
            "--exclude-module",
            "pandas",
            "--exclude-module",
            "IPython",
            "--exclude-module",
            "pytest",
            "--exclude-module",
            "PyQt6",
            "--exclude-module",
            "PySide6",
            "--exclude-module",
            "win32com",
            "--exclude-module",
            "setuptools",
        ]
    )
