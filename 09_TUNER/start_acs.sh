#!/bin/sh
# ACS Tuner Console — start script (Linux / Android Termux / macOS)
# Double-click it in a file manager, or run:  ./start_acs.sh
cd "$(dirname "$0")" || exit 1

if command -v python3 >/dev/null 2>&1; then
  PY=python3
elif command -v python >/dev/null 2>&1; then
  PY=python
else
  echo "Python 3 was not found on this device."
  echo "Install Python 3 (free) and run this file again."
  echo "  Android Termux:  pkg install python"
  echo "  Linux:           use your package manager, e.g. sudo apt install python3"
  exit 1
fi

echo "Starting the ACS Tuner Console..."
exec "$PY" ui/server.py --open
