#!/bin/sh
# ACS Tuner desktop app — Linux / macOS / Termux launcher.
# Runs the app from source with the project venv when present.
set -e
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
TUNER=$(dirname "$HERE")
PY="$TUNER/.venv/bin/python"
[ -x "$PY" ] || PY=$(command -v python3 || true)
if [ -z "$PY" ]; then
  echo "Python 3 is needed to run the ACS Tuner app. Install Python 3 first."
  exit 1
fi
exec "$PY" "$HERE/acs_app.py" "$@"
