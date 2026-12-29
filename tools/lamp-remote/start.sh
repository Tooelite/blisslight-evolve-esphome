#!/usr/bin/env bash
# Lamp Remote - setup + start (portable: callable from any directory).
# Detects python3, creates/uses a virtual environment, installs the Python
# packages, checks the config, then starts app.py in the background.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

# --- config check (fail fast, before anything else) ---
if [ ! -f config.local.yaml ]; then
  echo "Error: config.local.yaml not found."
  echo "Copy config.example.yaml to config.local.yaml and fill in lamp.host and lamp.api_key:"
  echo "  cp config.example.yaml config.local.yaml"
  exit 1
fi

# --- python detection ---
if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 not found. Install Python 3 first, e.g.: sudo apt install python3 python3-venv python3-pip"
  exit 1
fi
echo "python3: $(command -v python3) ($("$(command -v python3)" --version 2>&1))"

# --- virtual environment: reuse an existing .venv, otherwise create one ---
if [ -f .venv/bin/activate ]; then
  echo "Using existing virtual environment .venv"
  . .venv/bin/activate
elif python3 -m venv .venv 2>/dev/null; then
  echo "Created virtual environment .venv"
  . .venv/bin/activate
else
  echo "venv could not be created (python3-venv missing?) - falling back to 'pip install --user'"
fi

# --- pip detection (in the active environment) ---
if ! python3 -m pip --version >/dev/null 2>&1; then
  echo "Error: pip is missing. Install it first, e.g.: sudo apt install python3-pip (or python3-venv for the .venv)"
  exit 1
fi

# --- install packages (into .venv if active, otherwise --user) ---
if [ -n "${VIRTUAL_ENV:-}" ]; then
  python3 -m pip install --disable-pip-version-check -q -r requirements.txt
else
  python3 -m pip install --disable-pip-version-check -q --user -r requirements.txt
fi

# --- preflight: all required packages importable ---
python3 - <<'PYEOF'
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

# --- already running? ---
if [ -f lamp-remote.pid ] && kill -0 "$(cat lamp-remote.pid)" 2>/dev/null; then
  echo "Lamp Remote is already running (PID $(cat lamp-remote.pid))."
  exit 0
fi

# --- start in background ---
nohup python3 app.py > lamp-remote.log 2>&1 &
echo $! > lamp-remote.pid
echo "Lamp Remote started (PID $(cat lamp-remote.pid)) - UI per config.local.yaml (ui.host/ui.port, default http://127.0.0.1:8080), log: lamp-remote.log"
