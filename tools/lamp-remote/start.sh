#!/usr/bin/env bash
# Lamp Remote - start (portable: callable from any directory)
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

# an existing virtual env next to the app is used automatically
if [ -f .venv/bin/activate ]; then
  . .venv/bin/activate
fi

# preflight: python3 + required packages
python3 - <<'PYEOF'
import importlib, sys
for pkg in ("aioesphomeapi", "flask", "yaml"):
    try:
        importlib.import_module(pkg)
    except ImportError:
        sys.exit("Error: Python package '%s' is missing - run 'pip install -r requirements.txt' (or inside the .venv)." % pkg)
PYEOF

if [ -f lamp-remote.pid ] && kill -0 "$(cat lamp-remote.pid)" 2>/dev/null; then
  echo "Lamp Remote is already running (PID $(cat lamp-remote.pid))."
  exit 0
fi

nohup python3 app.py > lamp-remote.log 2>&1 &
echo $! > lamp-remote.pid
echo "Lamp Remote started (PID $(cat lamp-remote.pid)) - UI per config.local.yaml (ui.host/ui.port, default http://127.0.0.1:8080)"
