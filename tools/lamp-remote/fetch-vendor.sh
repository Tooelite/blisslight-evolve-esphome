#!/usr/bin/env bash
# Lamp Remote - download the pinned frontend vendor files (Bulma CSS, Alpine.js)
# into static/vendor/ and verify their sha256 against vendor.lock.
# Called by start.sh. Needs network only when a file is missing or fails
# verification - same as 'pip install' on the first run. The app itself then
# runs fully offline.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
# interpreter to use (start.sh passes the one it detected; default: python3)
PY="${1:-python3}"

"$PY" - "$DIR" "$DIR/vendor.lock" <<'PYEOF'
import hashlib, json, sys, urllib.request
from pathlib import Path

base = Path(sys.argv[1])
lock = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
vendor = base / "static" / "vendor"
vendor.mkdir(parents=True, exist_ok=True)

ok = True
for f in lock["files"]:
    dest = vendor / f["name"]
    want = f["sha256"]
    if dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest() == want:
        print(f"vendor OK (cached): {f['name']}")
        continue
    print(f"downloading {f['name']} ({f['version']}, {f['license']}) from {f['url']} ...")
    try:
        data = urllib.request.urlopen(f["url"], timeout=30).read()
    except Exception as exc:
        print(f"Error: download of {f['name']} failed: {exc}")
        ok = False
        continue
    got = hashlib.sha256(data).hexdigest()
    if got != want:
        print(f"Error: sha256 mismatch for {f['name']}: got {got}, want {want} - file not written")
        ok = False
        continue
    dest.write_bytes(data)
    print(f"vendor OK: {f['name']} ({len(data)} bytes, sha256 verified)")

sys.exit(0 if ok else 1)
PYEOF
