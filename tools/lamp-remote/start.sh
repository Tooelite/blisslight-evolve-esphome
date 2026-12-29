#!/usr/bin/env bash
# Lamp Remote - setup + start (portable: callable from any directory).
# Detects a python interpreter, creates/uses an app-local virtual environment,
# installs the Python packages, guards against double starts, then starts app.py
# in the background. The lamp config (config.local.yaml) is handled by the app
# itself: on first start the web UI shows a setup form and creates the file.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

# --- no config check here: config.local.yaml is optional. A missing file is
# handled entirely by the app/UI (setup form on first open, see app.py);
# validity of an existing file is checked by app.py at startup. ---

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

# Release the start-guard lock BEFORE spawning the app (and keep fd 9 from
# being inherited): app.py takes an exclusive flock on the SAME
# lamp-remote.lock itself via a fresh open() of the file, and flock() treats
# an inherited fd as a separate lock holder. While we keep fd 9 locked, the
# app can never acquire the lock and exits immediately with "already
# running", which start.sh then reports as "exited during startup".
# After this point the app-level lock plus the pid file are the guards.
exec 9>&-

# --- start in background; the app takes the lock itself and writes the pid file
# plus the UI URL (lamp-remote.url), which we print so it can be opened directly ---
nohup "$PYTHON" "$DIR/app.py" > "$DIR/lamp-remote.log" 2>&1 &
APP_PID=$!
for _ in $(seq 1 50); do
  if [ -f "$DIR/lamp-remote.pid" ] && kill -0 "$(cat "$DIR/lamp-remote.pid")" 2>/dev/null; then
    URL="$(cat "$DIR/lamp-remote.url" 2>/dev/null || echo 'http://127.0.0.1:8080')"
    echo "Lamp Remote started (PID $(cat "$DIR/lamp-remote.pid"))"
    echo "Open in the browser: $URL"
    echo "Log: $DIR/lamp-remote.log"
    exit 0
  fi
  if ! kill -0 "$APP_PID" 2>/dev/null; then
    echo "Error: Lamp Remote exited during startup - see $DIR/lamp-remote.log"
    exit 1
  fi
  sleep 0.1
done
URL="$(cat "$DIR/lamp-remote.url" 2>/dev/null || echo 'http://127.0.0.1:8080')"
echo "Lamp Remote is starting (PID $APP_PID) - open in the browser: $URL"
echo "Log: $DIR/lamp-remote.log"
