# ACS Tuner — Desktop App

A real windowed program. No browser, no web server — the window is the app.

## What it does

- **Dashboard** — open a controller file (a "dump") and see what it is:
  the controller family, the vehicle it belongs to, and whether every
  part's safety numbers check out.
- **Firmware** — the visual view: a colored map of the file's parts, a
  graph of how dense each slice of the program is, and the function list
  from the preserved deep analysis (Ghidra) with each function's workings
  readable. The function list needs the preserved analysis file, which
  lives on the shop computer only — on other computers this view still
  shows the live map and graph from your file.
- **Maps** — the calibration settings list. Search it, pick a setting,
  and see its values as a colored grid, read live from your opened file.
- **Try a Change** — change a value on a working copy only. Your original
  file is never touched. If the safety numbers do not check out after the
  change, the change is refused and thrown away.
- **Connect** — a practice device (simulator) that reads from your opened
  file, plus an experimental read-only probe for wireless OBD plugs
  (ELM327 / Vpecker type). The probe can only ask questions — engine
  speed, vehicle speed, temperatures — behind three safety confirmations.
  Workshop connections stay locked. Nothing in this app can write to or
  flash a controller.

## How to run it

Packaged build (from the GitHub release): unzip, open the folder, run
**ACS-Tuner** (Windows: `ACS-Tuner.exe`). Nothing to install.

From source: you need Python 3 with PySide6
(`pip install PySide6`), then run `run_app.bat` (Windows) or
`run_app.sh` (Linux/macOS) in this folder, or `python acs_app.py`.

## Honest limits

- ACDelco E98 is the only fully worked controller so far. Other
  controllers show their real support level, and changes to unverified
  controllers are refused by design.
- The wireless plug probe has not yet been exercised against a real
  vehicle in this build — its locked state and read-only list are
  enforced in code. First real use is a session with the plug and a
  vehicle present.
- The full 853-setting list and the preserved analysis file are
  shop-computer material and are never included in downloads; the app
  uses them automatically when they are present.
