#!/usr/bin/env bash
# Lamp Remote - Start (portabel: aus jedem Verzeichnis aufrufbar)
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

# vorhandener virtueller Env neben der App wird automatisch verwendet
if [ -f .venv/bin/activate ]; then
  . .venv/bin/activate
fi

# Preflight: python3 + benoetigte Pakete
python3 - <<'PYEOF'
import importlib, sys
for pkg in ("aioesphomeapi", "flask", "yaml"):
    try:
        importlib.import_module(pkg)
    except ImportError:
        sys.exit("Fehler: Python-Paket '%s' fehlt - bitte 'pip install -r requirements.txt' (bzw. im .venv) ausfuehren." % pkg)
PYEOF

if [ -f lamp-remote.pid ] && kill -0 "$(cat lamp-remote.pid)" 2>/dev/null; then
  echo "Lamp Remote laeuft bereits (PID $(cat lamp-remote.pid))."
  exit 0
fi

nohup python3 app.py > lamp-remote.log 2>&1 &
echo $! > lamp-remote.pid
echo "Lamp Remote gestartet (PID $(cat lamp-remote.pid)) - UI siehe config.local.yaml (ui.host/ui.port, Default http://127.0.0.1:8080)"
