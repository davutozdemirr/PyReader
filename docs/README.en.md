<p align="center">
  <img src="media/pyreader.gif" width="1120" alt="PyReader's animated 3D robot waving above a blue platform">
</p>

[ Türkçe ](../README.md) · [Privacy](../PRIVACY.md) · [Contributing](../CONTRIBUTING.md) · [Security](../SECURITY.md)

# PyReader

**A local Python process and bot manager for Windows.** See the cost of a Python script together with the browsers and Node processes it launches. Check its last successful operation, inspect recent output and compare CPU and memory trends. The desktop interface is in Turkish.

![PyReader dashboard showing synthetic process and resource data](media/dashboard.png)

## Run from source

Tested on Windows x64 with Python 3.14. Run these commands in PowerShell from the repository root.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe compile_player.py
.\.venv\Scripts\python.exe client\PyReader.py
```

The build requirements include the Zig compiler. For a Python-only fallback, use `requirements.txt` and run `prepare_assets.py` instead of `compile_player.py` to assemble the ten local archive parts and verify their SHA-256 digest. To build a single Windows executable, run `.\.venv\Scripts\python.exe build.py`. The output is `dist\PyReader.exe`. Running bots still requires a Python interpreter with their dependencies.

## Try an offline bot

1. Open **Bot merkezi → Yeni profil**. Pick [pulse_demo.py](../examples/pulse_demo.py) as the script.
2. Set **Sinyal süresi** to `10` seconds. Leave recovery disabled and the schedule blank.
3. Select **Kaydet → Başlat**. Open **Konsol** to see the output.

The sample completes ten batches in about twenty seconds. Each successful batch prints `PYREADER_OK` on its own line. The supervisor consumes this line and updates the last success time. For an existing job, send the signal only after the operation succeeds, or point the profile to a file that is updated after successful work.

## Controls

| Interface | What to expect |
| --- | --- |
| **CPU + / RAM +** | Each accessible child is counted once under its nearest visible Python ancestor. A tilde marks an estimate. |
| **Bot merkezi** | Group profiles by project, set daily start and stop times, configure alerts and monitor recent activity. |
| **Konsol** | Up to 300 lines of in-memory output per managed bot. Pause display or filter for errors. |
| **Geçmiş** | One local sample per minute, with 1, 6 and 24 hour views. |
| **Uyarılar** | CPU and RAM alerts after two consecutive samples above the chosen limit. |
| **Tepsiye al** | Hide the window while the scheduler and enabled monitoring stay active. |

![CPU and memory chart for a fictional bot](media/history.png)

Automatic recovery is off by default. Opting in allows three retries in ten minutes, with delays of 5, 15 and 45 seconds after failures. Recovery from a stalled job also requires at least one successful heartbeat. Only bots started by the current session through the bot center are eligible for automatic control. Avoid enabling a second supervisor for the same script.

Schedules use local time and require PyReader to be running. Turning off automatic scans pauses resource alerts and historical sampling until the next scan.

## Rendering and privacy

The [3D scene](../model.frag) is rendered ahead of time. Version 4.1 uses a [native player](../native/player.c) with an independent Windows timer and fixed buffers. The player targets 60 FPS, skips stale frames and sleeps while hidden. The UI and render threads use above-normal scheduling priority. Scan workers request this priority only while sampling. The [fallback player](../client/motion.py) can adapt to 30 FPS.

Run `.\.venv\Scripts\python.exe tools\benchmark.py --seconds 30` with the robot visible to observe frame delivery under your current load. The tool counts successful drawing calls, reports simultaneous high CPU and memory samples separately and generates no additional stress workload. This is not a monitor refresh rate measurement or a frame rate guarantee.

Settings and metrics are stored locally in `%LOCALAPPDATA%\PyReader`. Exports omit command lines and full paths but retain script names and process IDs. Review exports and screenshots before sharing. The images in this repository use synthetic data.

Run `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` to test the core behavior. Check a clean release folder with `py -3.14 tools\check_release.py` or use `--index` to review the Git index. These checks complement manual review.
