#!/usr/bin/env python3
"""
Lamp Remote - helper app for the Debian laptop (XFCE).

Polls the lamp (ESPHome Native API, encrypted, TCP 6053) with the API key and
shows entities near-real-time in the browser (localhost). Plus remote control:
switch light/laser/motor/switches, set brightness and motor speed.

Config: config.local.yaml next to this file (git-ignored, never commit it).
The file is OPTIONAL: when it does not exist, the app starts anyway and the web
UI shows a one-time setup form (lamp host + API key, like the connect screen in
the Android app). Saving creates config.local.yaml with mode 600 and connects
immediately; deleting the file shows the setup form again. The app is portable:
the config is resolved relative to this file.

    lamp:
      host: 192.168.x.x
      port: 6053
      api_key: "<32-byte key, base64, from api.encryption.key>"
    ui:
      host: 127.0.0.1
      port: 8080
      poll_ms: 500

UI: templates/index.html + static/app.js (Bulma CSS + Alpine.js, vendored into
static/vendor/ by fetch-vendor.sh - the app runs fully offline).

Start: ./start.sh  (stop: ./stop.sh)  Browser: http://127.0.0.1:8080
A present but invalid config aborts with a clear error message.

Behavior modeled on the Android app (Bliss Lite): reconnect with backoff
1 s -> 16 s (reset after a stable connection), keepalive every 20 s,
connect timeout 5 s, entities grouped by function, command feedback.
Host/port/key validation mirrors Endpoint.kt of the Android app.
"""

import asyncio
import atexit
import base64
import fcntl
import os
import re
import threading
import time
from ipaddress import ip_address
from pathlib import Path

import yaml
from flask import Flask, jsonify, request, render_template

# ---------------------------------------------------------------------------
# Config (what/where): config.local.yaml next to this file, git-ignored.
# Resolved relative to this file, so the app runs from any working directory
# (portable); nothing is hardcoded. A MISSING file is not an error (setup form
# in the UI handles first start); a present but invalid file aborts with a
# clear message instead of a traceback.
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.local.yaml"
LOCK_PATH = BASE_DIR / "lamp-remote.lock"   # single-instance lock, see __main__
PID_PATH = BASE_DIR / "lamp-remote.pid"     # written by the app itself, see __main__
URL_PATH = BASE_DIR / "lamp-remote.url"     # UI URL for start.sh to print, see __main__


def _load_config():
    """Read config.local.yaml. Missing file -> defaults, unconfigured (the web
    UI shows the setup form). Present but invalid -> SystemExit with a clear
    message (validity is checked here at startup, not by start.sh)."""
    if not CONFIG_PATH.exists():
        return {"configured": False, "host": "", "port": 6053, "api_key": "",
                "ui_host": "127.0.0.1", "ui_port": 8080, "poll_ms": 500, "read_only": False}
    try:
        cfg = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        raise SystemExit(f"invalid config.local.yaml: {exc!r} (see config.example.yaml)")
    if not isinstance(cfg, dict):
        raise SystemExit("invalid config.local.yaml: expected a mapping with 'lamp' and 'ui' "
                         "(see config.example.yaml)")
    try:
        lamp = cfg.get("lamp") or {}
        ui = cfg.get("ui") or {}
        host = str(lamp.get("host", "")).strip()
        api_key = str(lamp.get("api_key", "")).strip()
        return {
            "configured": bool(host and api_key),
            "host": host,
            "port": int(lamp.get("port", 6053)),
            "api_key": api_key,
            "ui_host": str(ui.get("host", "127.0.0.1")),
            "ui_port": int(ui.get("port", 8080)),
            "poll_ms": int(ui.get("poll_ms", 500)),
            "read_only": bool(ui.get("read_only", False)),
        }
    except (TypeError, ValueError) as exc:
        raise SystemExit(
            f"invalid config.local.yaml: {exc!r} - expected keys: lamp.host, lamp.port, "
            "lamp.api_key, ui.host, ui.port, ui.poll_ms, ui.read_only (see config.example.yaml)"
        )


def _valid_key(key):
    """ESPHome Native API key: base64-encoded, exactly 32 bytes, not all zero
    (same rule as Endpoint.decodeKey in the Android app)."""
    try:
        raw = base64.b64decode(key, validate=True)
    except Exception:
        return False
    return len(raw) == 32 and any(raw)


_HOST_RE = re.compile(
    r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*$"
)


def _normalize_host(value):
    """Host rules like Endpoint.normalizeHost in the Android app: trimmed,
    lowercased, no trailing dot; an IPv6 literal must parse as IPv6, otherwise
    a hostname or IPv4 literal (matched by the hostname pattern), 1..253 chars.
    Returns the normalized host or None."""
    host = value.strip().rstrip(".").lower()
    literal = host[1:-1] if host.startswith("[") and host.endswith("]") else host
    if ":" in literal:
        try:
            if ip_address(literal).version != 6:
                return None
        except ValueError:
            return None
        return literal
    if not (1 <= len(host) <= 253) or not _HOST_RE.match(host):
        return None
    return host


_cfg = _load_config()
LISTEN_HOST = _cfg["ui_host"]
LISTEN_PORT = _cfg["ui_port"]
POLL_MS = _cfg["poll_ms"]
READ_ONLY = _cfg["read_only"]

# The Native API key must be exactly 32 bytes, base64-encoded (ESPHome api.encryption.key).
if _cfg["api_key"] and not _valid_key(_cfg["api_key"]):
    raise SystemExit("lamp.api_key must be base64-encoded 32 bytes, not all zero "
                     "(ESPHome api.encryption.key)")

# Reconnect behavior like in the Android app (LampViewModel.scheduleReconnect)
BACKOFF_START_S = 1.0
BACKOFF_MAX_S = 16.0
PING_S = 20.0          # keepalive interval
CONNECT_TIMEOUT_S = 5.0

# ---------------------------------------------------------------------------
# Shared state (what): everything the UI needs. The API thread writes, the
# Flask handlers read snapshots - both under one lock, so no torn reads.
# ---------------------------------------------------------------------------
_lock = threading.RLock()   # reentrant: api_loop holds the lock while calling _store()
_entities = {}   # entity key -> full raw record {group, type, name, state, attrs, updated, ...}
_device = {}     # all device_info fields (name, esphome_version, mac_address, ...)
_conn = {"status": "unconfigured" if not _cfg["configured"] else "connecting",
         "detail": "", "next_retry_in": None, "since": None}
_last_command = {"service": None, "entity_id": None, "ok": None, "error": None, "ts": None}

# current lamp connection target (host/port/api_key); changed at runtime only by
# the first-run setup form (/api/setup). _target_gen lets api_loop notice a change.
_target = {"host": _cfg["host"], "port": _cfg["port"], "api_key": _cfg["api_key"]}
_target_gen = 0


def _target_snapshot():
    with _lock:
        return _target_gen, dict(_target)


from collections import deque
# Ring buffers (what): last 200 entries each, so the UI can show recent history
# without growing memory. The event log is recorded server-side on every state
# transition (when), so even a button press shorter than the UI poll interval
# is captured (that is what the USB-C button diagnosis needs).
_logs = deque(maxlen=200)   # device logs (only arrive if logger is enabled in the firmware YAML)
_events = deque(maxlen=200)   # state transitions with timestamps

# expected object_ids per function (Android app: LampEntities)
EXPECTED = {
    "nebula": {"rgb_light", "rgbw_light"},
    "laser": {"laser", "star_laser"},
    "motor": {"motor", "star_motor"},
}


def _group_of(e):
    oid = (e.object_id or "").lower()
    name = (e.name or "").lower()
    if e.type == "binary_sensor" and ("button" in oid or "button" in name):
        return "button"
    if e.type == "light":
        if oid in EXPECTED["nebula"] or "nebula" in name or "light" in oid:
            return "nebula"
        if oid in EXPECTED["laser"] or "laser" in name:
            return "laser"
        return "light"
    if e.type == "fan":
        return "motor" if (oid in EXPECTED["motor"] or "motor" in name) else "fan"
    if e.type == "switch":
        return "switch"
    return "other"


def _jsonable(v):
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _jsonable(x) for k, x in v.items()}
    return str(v)


def _store(e):
    """Store one entity update (what): keep every field the API sends, unfiltered
    (full raw dump incl. all attributes). If the state changed, append an event
    to the server-side log (see _events above)."""
    with _lock:
        prev_state = _entities.get(e.key, {}).get("state")
        d = {}
        for k, v in vars(e).items():
            if k.startswith("_"):
                continue
            if k == "raw_state":
                d["state"] = v.state
                d["attrs"] = _jsonable(dict(v.attributes))
            else:
                d[k] = _jsonable(v)
        d["group"] = _group_of(e)
        d["updated"] = time.strftime("%H:%M:%S")
        _entities[e.key] = d
        if prev_state is not None and prev_state != d.get("state"):
            _events.append({"ts": d["updated"], "entity_id": d.get("object_id") or str(e.key),
                            "name": d.get("name"), "from": prev_state, "to": d.get("state")})


def _on_log(msg):
    with _lock:
        entry = {"ts": time.strftime("%H:%M:%S")}
        if hasattr(msg, "message"):
            entry.update(level=str(getattr(msg, "level", "")),
                         tag=str(getattr(msg, "tag", "")),
                         message=str(msg.message))
        else:
            entry["message"] = str(msg)
        _logs.append(entry)


async def api_loop():
    """Background loop (how): connect to the lamp, read device_info and list all
    entities, then subscribe to state changes and keep the connection alive with
    a ping every PING_S. On any error (when): reconnect with exponential backoff
    1 s -> 16 s, reset after a stable connection - same as the Android app
    (LampViewModel.scheduleReconnect). When no lamp is configured yet (first
    start, no config.local.yaml), it waits in status "unconfigured" until the
    setup form saves a target. Runs forever in a daemon thread."""
    import aioesphomeapi

    delay = BACKOFF_START_S
    seen_gen = None
    while True:
        gen, tgt = _target_snapshot()
        if gen != seen_gen:          # target changed via the setup form -> start over
            seen_gen = gen
            delay = BACKOFF_START_S
        if not tgt["host"] or not tgt["api_key"]:
            with _lock:
                _conn.update(status="unconfigured",
                             detail="no lamp configured (setup form in the UI)",
                             next_retry_in=None, since=None)
            await asyncio.sleep(0.5)
            continue
        with _lock:
            _conn.update(status="connecting", detail=f"{tgt['host']}:{tgt['port']}",
                         next_retry_in=None, since=None)
        try:
            client = aioesphomeapi.APIClient(
                host=tgt["host"], port=tgt["port"], password=None, noise_psk=tgt["api_key"]
            )
            await asyncio.wait_for(client.connect(), CONNECT_TIMEOUT_S)
            info = await client.device_info()
            lst = await client.list_entities()
            with _lock:
                _device.clear()
                for k, v in vars(info).items():   # all device_info fields, not just name/version/MAC
                    if not k.startswith("_"):
                        _device[k] = _jsonable(v)
                _device["mac"] = _device.get("mac_address")
                _entities.clear()
                for e in lst:
                    _store(e)
                _conn.update(status="connected", detail="", next_retry_in=None, since=time.time())
            delay = BACKOFF_START_S  # reset after a stable connection
            client.subscribe_states(lambda st: _store(st))
            client.subscribe_logs(_on_log)
            while True:  # keepalive: dead connections are detected at the next call
                await asyncio.sleep(PING_S)
                await asyncio.wait_for(client.device_info(), CONNECT_TIMEOUT_S)
                if _target_snapshot()[0] != seen_gen:
                    break  # target changed (setup form) -> reconnect with the new target
        except Exception as exc:
            with _lock:
                _conn.update(status="reconnecting", detail=f"{exc.__class__.__name__}: {exc}",
                             next_retry_in=delay, since=None)
            await asyncio.sleep(delay)
            delay = min(delay * 2, BACKOFF_MAX_S)


threading.Thread(target=lambda: asyncio.run(api_loop()), daemon=True).start()

app = Flask(__name__)


@app.route("/")
def index():
    """Serve the single-page UI (templates/index.html, Bulma + Alpine.js,
    assets in static/). Poll interval and read-only flag are injected as
    data-* attributes on <body>."""
    return render_template("index.html", poll_ms=POLL_MS, read_only="true" if READ_ONLY else "false")


@app.route("/api/state")
def api_state():
    """GET snapshot for the UI poll (what): connection status, device info, all
    entities with attributes, last command result, event log, device logs.
    Plus setup_required (true while config.local.yaml does not exist) and the
    current target host/port - never the API key."""
    with _lock:
        _, tgt = _target_snapshot()
        snap = {
            "conn": dict(_conn),
            "device": dict(_device),
            "entities": dict(_entities),
            "last_command": dict(_last_command),
            "logs": list(_logs),
            "events": list(_events),
            "last_update": time.strftime("%H:%M:%S"),
            "setup_required": not CONFIG_PATH.exists(),
            "target": {"host": tgt["host"], "port": tgt["port"]},
        }
    return jsonify(snap)


@app.route("/api/setup", methods=["POST"])
def api_setup():
    """POST the first-run setup form (what): {host, port, api_key}. Allowed ONLY
    while config.local.yaml does not exist yet (first start); afterwards the
    config is edited manually and the app restarted. Validation mirrors the
    Android app (Endpoint.kt): normalized host, port 1..65535, key = base64 of
    exactly 32 non-zero bytes. On success the file is written with mode 600
    (git-ignored; on the laptop file permissions are the at-rest protection
    instead of the Android Keystore) and the API loop connects immediately."""
    global _target_gen
    if CONFIG_PATH.exists():
        return jsonify({"error": "config.local.yaml already exists - edit it manually and restart"}), 409
    body = request.get_json(force=True) or {}
    host = _normalize_host(str(body.get("host", "")))
    if not host:
        return jsonify({"error": "host must be a hostname or IP address (1..253 chars)"}), 400
    try:
        port = int(body.get("port", 6053))
    except (TypeError, ValueError):
        return jsonify({"error": "port must be a number in 1..65535"}), 400
    if not 1 <= port <= 65535:
        return jsonify({"error": "port must be a number in 1..65535"}), 400
    api_key = str(body.get("api_key", "")).strip()
    if not _valid_key(api_key):
        return jsonify({"error": "api_key must be base64 of exactly 32 bytes, not all zero "
                                 "(api.encryption.key from the ESPHome YAML)"}), 400

    cfg = {
        "lamp": {"host": host, "port": port, "api_key": api_key},
        "ui": {"host": LISTEN_HOST, "port": LISTEN_PORT, "poll_ms": POLL_MS, "read_only": READ_ONLY},
    }
    text = ("# Lamp Remote - local config, created by the setup form in the web UI.\n"
            "# Git-ignored, never committed. Delete this file to show the setup form again.\n"
            + yaml.safe_dump(cfg, sort_keys=False))
    CONFIG_PATH.write_text(text, encoding="utf-8")
    os.chmod(CONFIG_PATH, 0o600)
    with _lock:
        _target.update(host=host, port=port, api_key=api_key)
        _target_gen += 1
    return jsonify({"ok": True, "host": host, "port": port})


@app.route("/api/command", methods=["POST"])
def api_command():
    """POST a service call (e.g. light.turn_on with brightness). Rejected with
    403 in read-only mode and with 409 while no lamp is configured. Opens a
    short-lived API connection per command, runs it in a worker thread, and
    records the outcome in _last_command so the UI can show success/failure
    (not fire-and-forget)."""
    if READ_ONLY:
        return jsonify({"error": "read-only mode (ui.read_only: true)"}), 403
    _, tgt = _target_snapshot()
    if not tgt["host"] or not tgt["api_key"]:
        return jsonify({"error": "not configured - use the setup form first"}), 409
    body = request.get_json(force=True)
    entity_id = body["entity_id"]
    service = body["service"]
    data = body.get("data", {})

    async def run():
        import aioesphomeapi
        client = aioesphomeapi.APIClient(
            host=tgt["host"], port=tgt["port"], password=None, noise_psk=tgt["api_key"]
        )
        await asyncio.wait_for(client.connect(), CONNECT_TIMEOUT_S)
        try:
            await client.execute_service(service, data)
            return None
        finally:
            await client.disconnect()

    def runner():
        err = None
        try:
            asyncio.run(run())
        except Exception as exc:
            err = f"{exc.__class__.__name__}: {exc}"
        with _lock:
            _last_command.update(service=service, entity_id=entity_id, ok=err is None,
                                 error=err, ts=time.strftime("%H:%M:%S"))

    threading.Thread(target=runner, daemon=True).start()
    return jsonify({"accepted": True})


if __name__ == "__main__":
    # Single instance: hold an exclusive lock for the whole runtime and write
    # the pid file ourselves (start.sh only launches us and checks both).
    _lock_fh = open(LOCK_PATH, "w")
    try:
        fcntl.flock(_lock_fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("Lamp Remote is already running (lamp-remote.lock is held by another process).")
    PID_PATH.write_text(str(os.getpid()), encoding="utf-8")
    URL_PATH.write_text(f"http://{LISTEN_HOST}:{LISTEN_PORT}\n", encoding="utf-8")
    atexit.register(lambda: PID_PATH.unlink(missing_ok=True))
    atexit.register(lambda: URL_PATH.unlink(missing_ok=True))
    _, tgt = _target_snapshot()
    lamp_desc = f"{tgt['host']}:{tgt['port']}" if tgt["host"] else "not configured (setup form in the web UI)"
    print(f"Lamp Remote: http://{LISTEN_HOST}:{LISTEN_PORT}  (lamp: {lamp_desc}, PID {os.getpid()})")
    app.run(host=LISTEN_HOST, port=LISTEN_PORT, debug=False)
