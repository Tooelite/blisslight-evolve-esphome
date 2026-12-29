#!/usr/bin/env bash
# Lamp Remote - setup + start (portable: callable from any directory).
# Detects a python interpreter, creates/uses an app-local virtual environment,
# installs the Python packages, notes a missing config (first start is configured
# via the setup form in the web UI), guards against double starts,
# then starts app.py in the background.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

# --- config check (existence only, informational; validity is checked by app.py
# at startup). A missing config.local.yaml is NOT an error: on first open the web
# UI shows a setup form (lamp host + API key) and saves it as config.local.yaml. ---
if [ ! -f config.local.yaml ]; then
  echo "Note: no config.local.yaml found - on first open the web UI shows a setup form"
  echo "      (lamp host + API key); saving creates config.local.yaml (mode 600, git-ignored)."
  echo "      To preconfigure manually instead: cp config.example.yaml config.local.yaml and edit it."
fi

# --- python detection (portable: app-local .venv first, then PATH lookup) ---
if [ -x "$DIR/.venv/bin/python" ]; then
  PYTHON="$DIR/.venv/bin/python"
  echo "Using app-local virtual environment: $PYTHON"
else
  PYTHON=""
  for cand in python3 python; do
    if command -v "$cand" >/dev/null 2>&1; then
      PYTHON="$(command -v "$cand")"
      break
    fi
  done
  if [ -z "$PYTHON" ]; then
    echo "Error: no python interpreter found (tried python3, python). Install Python 3 first, e.g.: sudo apt install python3 python3-venv python3-pip"
    exit 1
  fi
  echo "python: $PYTHON ($("$PYTHON" --version 2>&1))"
  if "$PYTHON" -m venv "$DIR/.venv" 2>/dev/null; then
    PYTHON="$DIR/.venv/bin/python"
    echo "Created app-local virtual environment .venv"
  else
    echo "venv could not be created (python3-venv missing?) - falling back to 'pip install --user' with $PYTHON"
  fi
fi

# --- pip detection (in the chosen environment) ---
if ! "$PYTHON" -m pip --version >/dev/null 2>&1; then
  echo "Error: pip is missing for $PYTHON. Install it first, e.g.: sudo apt install python3-pip (or python3-venv for the .venv)"
  exit 1
fi

# --- install packages (what: everything from requirements.txt; where: into the
# app-local .venv if present, otherwise into the user site-packages via --user).
# If this fails (e.g. no network), abort right here with a clear message: the
# preflight below would fail anyway, and the app must never start half-installed. ---
if [ -x "$DIR/.venv/bin/python" ]; then
  PIP_ARGS=()
else
  PIP_ARGS=(--user)
fi
if ! "$PYTHON" -m pip install --disable-pip-version-check -q "${PIP_ARGS[@]}" -r requirements.txt; then
  echo "Error: 'pip install -r requirements.txt' failed (network reachable? packages satisfiable?) - see pip output above."
  exit 1
fi

# --- vendor files (what: pinned Bulma CSS + Alpine.js into static/vendor/,
# sha256-verified against vendor.lock; needs network only when missing).
# After this the app runs fully offline. ---
if ! bash "$DIR/fetch-vendor.sh" "$PYTHON"; then
  echo "Error: could not fetch/verify the frontend vendor files - see output above."
  exit 1
fi

# --- preflight (what: prove the app can actually start): all three packages
# must be importable with the chosen interpreter. Catches a broken venv or a
# partial install even if pip exited 0. If any package is missing, list them
# and abort - nothing is started in that case. ---
"$PYTHON" - <<'PYEOF'
import importlib, sys
missing = []
for pkg in ("aioesphomeapi", "flask", "yaml"):
    try:
        importlib.import_module(pkg)
    except ImportError:
        missing.append(pkg)
if missing:
    sys.exit("Error: Python packages missing: %s - did 'pip install -r requirements.txt' fail?" % ", ".join(missing))
print("Python setup OK: all packages from requirements.txt are importable.")
PYEOF

# --- single instance: flock guards concurrent start.sh runs, the pid file guards sequential ones ---
exec 9>"$DIR/lamp-remote.lock"
if ! flock -n 9; then
  echo "Lamp Remote is already running (lamp-remote.lock is held)."
  exit 0
fi
if [ -f "$DIR/lamp-remote.pid" ]; then
  OLD_PID="$(cat "$DIR/lamp-remote.pid")"
  if kill -0 "$OLD_PID" 2>/dev/null; then
    echo "Lamp Remote is already running (PID $OLD_PID)."
    exit 0
  fi
  rm -f "$DIR/lamp-remote.pid"   # stale pid file from a dead run
fi

# --- start in background; the app takes the lock itself and writes the pid file ---
nohup "$PYTHON" app.py > lamp-remote.log 2>&1 &
APP_PID=$!
for _ in $(seq 1 50); do
  if [ -f "$DIR/lamp-remote.pid" ] && kill -0 "$(cat "$DIR/lamp-remote.pid")" 2>/dev/null; then
    echo "Lamp Remote started (PID $(cat "$DIR/lamp-remote.pid")) - UI per config.local.yaml (ui.host/ui.port, default http://127.0.0.1:8080), log: lamp-remote.log"
    exit 0
  fi
  if ! kill -0 "$APP_PID" 2>/dev/null; then
    echo "Error: Lamp Remote exited during startup - see lamp-remote.log"
    exit 1
  fi
  sleep 0.1
done
echo "Lamp Remote is starting (PID $APP_PID) - UI per config.local.yaml (default http://127.0.0.1:8080), log: lamp-remote.log"
