#!/usr/bin/env bash
# Lamp Remote - Stop ueber die PID-Datei
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
PIDFILE="$DIR/lamp-remote.pid"
if [ ! -f "$PIDFILE" ]; then
  echo "Keine PID-Datei gefunden - laeuft Lamp Remote nicht?"
  exit 1
fi
PID="$(cat "$PIDFILE")"
if kill -0 "$PID" 2>/dev/null; then
  kill "$PID"
  echo "Lamp Remote gestoppt (PID $PID)."
else
  echo "Prozess $PID lief nicht mehr."
fi
rm -f "$PIDFILE"
