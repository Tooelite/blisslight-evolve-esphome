#!/usr/bin/env bash
# Lamp Remote - stop (what: terminate the running app; how: via the pid file
# that app.py wrote at startup; where: next to this script, so it works from
# any working directory).
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
PIDFILE="$DIR/lamp-remote.pid"
if [ ! -f "$PIDFILE" ]; then
  echo "No PID file found - is Lamp Remote not running?"
  exit 1
fi
PID="$(cat "$PIDFILE")"
if kill -0 "$PID" 2>/dev/null; then
  kill "$PID"
  echo "Lamp Remote stopped (PID $PID)."
else
  echo "Process $PID was not running anymore."
fi
rm -f "$PIDFILE"
