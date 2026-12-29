#!/usr/bin/env python3
"""
Lamp Remote - helper app for the Debian laptop (XFCE).

Polls the lamp (ESPHome Native API, encrypted, TCP 6053) with the API key and
shows entities near-real-time in the browser (localhost). Plus remote control:
switch light/laser/motor/switches, set brightness and motor speed.

Config: config.local.yaml next to this file (git-ignored, never commit it).
The app is portable: the config is resolved relative to this file.

    lamp:
      host: 192.168.x.x
      port: 6053
      api_key: "<32-byte key, base64, from api.encryption.key>"
    ui:
      host: 127.0.0.1
      port: 8080
      poll_ms: 500

Start: ./start.sh  (stop: ./stop.sh)  Browser: http://127.0.0.1:8080
Starts only with a valid config, otherwise aborts with an error message.

Behavior modeled on the Android app (Bliss Lite): reconnect with backoff
1 s -> 16 s (reset after a stable connection), keepalive every 20 s,
connect timeout 5 s, entities grouped by function, command feedback.
"""

import asyncio
import atexit
import base64
import fcntl
import os
import threading
import time
from pathlib import Path

import yaml
from flask import Flask, jsonify, request, Response

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.local.yaml"
LOCK_PATH = BASE_DIR / "lamp-remote.lock"   # single-instance lock (see __main__)
PID_PATH = BASE_DIR / "lamp-remote.pid"     # written by the app itself (see __main__)

_cfg = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
LAMP_HOST = str(_cfg["lamp"]["host"]).strip()
LAMP_PORT = int(_cfg["lamp"].get("port", 6053))
API_KEY = str(_cfg["lamp"]["api_key"]).strip()
LISTEN_HOST = str(_cfg.get("ui", {}).get("host", "127.0.0.1"))
LISTEN_PORT = int(_cfg.get("ui", {}).get("port", 8080))
POLL_MS = int(_cfg.get("ui", {}).get("poll_ms", 500))
READ_ONLY = bool(_cfg.get("ui", {}).get("read_only", False))

if len(base64.b64decode(API_KEY)) != 32:
    raise SystemExit("lamp.api_key must be base64-encoded 32 bytes (ESPHome api.encryption.key)")

# Reconnect behavior like in the Android app (LampViewModel.scheduleReconnect)
BACKOFF_START_S = 1.0
BACKOFF_MAX_S = 16.0
PING_S = 20.0          # keepalive interval
CONNECT_TIMEOUT_S = 5.0

_lock = threading.RLock()   # reentrant: api_loop holds the lock while calling _store()
_entities = {}   # entity_id -> {group, type, name, state, attrs}
_device = {}
_conn = {"status": "connecting", "detail": "", "next_retry_in": None, "since": None}
_last_command = {"service": None, "entity_id": None, "ok": None, "error": None, "ts": None}

from collections import deque
_logs = deque(maxlen=200)   # device logs (only arrive if logger is enabled in the firmware YAML)
_events = deque(maxlen=200)   # state transitions, recorded server-side so no press is lost between UI polls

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
    # keep every field the API sends per entity (full raw dump, incl. all attributes)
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
    import aioesphomeapi

    delay = BACKOFF_START_S
    while True:
        with _lock:
            _conn.update(status="connecting", detail=f"{LAMP_HOST}:{LAMP_PORT}",
                         next_retry_in=None, since=None)
        try:
            client = aioesphomeapi.APIClient(
                host=LAMP_HOST, port=LAMP_PORT, password=None, noise_psk=API_KEY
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
        except Exception as exc:
            with _lock:
                _conn.update(status="reconnecting", detail=f"{exc.__class__.__name__}: {exc}",
                             next_retry_in=delay, since=None)
            await asyncio.sleep(delay)
            delay = min(delay * 2, BACKOFF_MAX_S)


threading.Thread(target=lambda: asyncio.run(api_loop()), daemon=True).start()

app = Flask(__name__)

INDEX_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Lamp Remote</title>
<style>
 body{font-family:sans-serif;background:#111;color:#eee;margin:1em;max-width:760px}
 h1{font-size:1.3em}
 #conn{font-weight:bold}
 .ok{color:#7bd88a}.bad{color:#ff7b72}.warn{color:#e3b341}
 .card{background:#1d1d1d;border-radius:8px;padding:.8em 1em;margin:.6em 0}
 .row{display:flex;justify-content:space-between;align-items:center;gap:1em}
 .muted{color:#999;font-size:.85em}
 button{background:#2b6cb0;color:#fff;border:0;border-radius:6px;padding:.4em .9em;cursor:pointer}
 button.off{background:#555}
 input[type=range]{width:180px}
 h2{font-size:1em;color:#9ecbff;margin:1em 0 .2em}
 #feedback{font-size:.85em;min-height:1.2em}
 #btnlog{white-space:pre-line;font-size:.8em;max-height:10em;overflow-y:auto}
 pre{font-size:.75em;max-height:16em;overflow:auto;background:#1a1a1a;padding:.5em;border-radius:6px}
</style>
</head>
<body>
<h1>Lamp Remote <span id="conn"></span></h1>
<div id="dev" class="muted"></div>
<div id="feedback"></div>
<div id="cards"></div>
<h2>Event log (state transitions, USB-C diagnosis)</h2>
<div id="btnlog" class="muted"></div>
<details><summary>Raw state (full JSON: all entities, all attributes)</summary><pre id="raw"></pre></details>
<details><summary>Device logs (only if logger is enabled in the firmware YAML)</summary><pre id="logs"></pre></details>
<script>
const fmt = s => (s===undefined||s===null)?"-":s;
const READ_ONLY = __READ_ONLY__;
const groupTitles = {button:'Cable button', nebula:'Nebula', laser:'Laser', motor:'Motor', light:'Lights', fan:'Fan', switch:'Switches', other:'Other'};
const groupOrder = ['button','nebula','laser','motor','light','fan','switch','other'];
async function refresh(){
  const r = await fetch('/api/state'); const d = await r.json();
  const c = d.conn;
  const el = document.getElementById('conn');
  if(c.status==='connected'){el.className='ok';el.textContent='● connected';}
  else if(c.status==='connecting'){el.className='warn';el.textContent='● connecting…';}
  else {el.className='bad';el.textContent='○ reconnect in '+fmt(c.next_retry_in)+' s ('+fmt(c.detail)+')';}
  document.getElementById('dev').textContent = d.device.name
    ? `${d.device.name} · ESPHome ${d.device.esphome_version||'?'} · MAC ${d.device.mac||'?'} · last state update ${d.last_update||'-'}`
    : 'no connection';
  const fb = document.getElementById('feedback');
  if(d.last_command && d.last_command.service){
    const lc = d.last_command;
    fb.className = lc.ok ? 'ok' : 'bad';
    fb.textContent = `${lc.ts} ${lc.service} → ${lc.entity_id}: ${lc.ok?'OK':('ERROR: '+lc.error)}`;
  }
  const host = document.getElementById('cards'); host.innerHTML='';
  const groups = {};
  for(const [id,e] of Object.entries(d.entities)){ (groups[e.group]=groups[e.group]||[]).push([id,e]); }
  for(const g of groupOrder){
    if(!groups[g]) continue;
    const h = document.createElement('h2'); h.textContent = groupTitles[g]||g; host.appendChild(h);
    for(const [id,e] of groups[g].sort((a,b)=>a[1].name.localeCompare(b[1].name))){
      const card = document.createElement('div'); card.className='card';
      const on = e.state==='on' || e.state===true || e.state==='ON';
      let html = `<div class="row"><b>${e.name}</b><span>${fmt(e.state)} <span class="muted">(${e.object_id||e.type})</span></span></div>`;
      if(g==='button'){
        html = `<div class="row"><b>${e.name}</b><span style="font-size:1.3em">${on?'⬤ pressed':'○ released'}</span></div>
          <div class="row muted"><span>last change: ${e.updated||'-'}</span></div>`;
      } else if(e.type==='light'){
        const bri = Math.round((e.attrs.brightness??255)/255*100);
        if(!READ_ONLY) html += `<div class="row"><span class="muted">Brightness ${on?bri:0}%</span>
          <span><input type="range" min="1" max="100" value="${on?bri:100}" onchange="cmd('${id}','light.turn_on',{brightness:Math.round(this.value/100*255)})">
          <button class="${on?'':'off'}" onclick="cmd('${id}','light.${on?'turn_off':'turn_on'}')">${on?'Off':'On'}</button></span></div>`;
      } else if(e.type==='fan'){
        const sp = e.attrs.percentage ?? (on?50:0);
        if(!READ_ONLY) html += `<div class="row"><span class="muted">Speed ${fmt(sp)}%</span>
          <span><input type="range" min="0" max="100" value="${sp}" onchange="cmd('${id}','fan.set_speed',{speed:this.value})">
          <button class="${on?'':'off'}" onclick="cmd('${id}','fan.${on?'turn_off':'turn_on'}')">${on?'Off':'On'}</button></span></div>`;
      } else if(e.type==='switch'){
        if(!READ_ONLY) html += `<div class="row"><span></span><button class="${on?'':'off'}" onclick="cmd('${id}','switch.${on?'turn_off':'turn_on'}')">${on?'Off':'On'}</button></div>`;
      }
      for(const [k,v] of Object.entries(e.attrs||{}).sort((a,b)=>a[0].localeCompare(b[0]))){
        html += `<div class="row muted"><span>${k}</span><span>${typeof v==='object'?JSON.stringify(v):String(v)}</span></div>`;
      }
      card.innerHTML = html; host.appendChild(card);
    }
  }
  document.getElementById('btnlog').textContent = (d.events||[]).slice().reverse()
    .map(ev=>`${ev.ts}  ${ev.name||ev.entity_id}: ${ev.from} -> ${ev.to}`).join('\n');
  document.getElementById('raw').textContent = JSON.stringify(d, null, 1);
  document.getElementById('logs').textContent = (d.logs||[]).map(l=>`${l.ts} [${l.level||''}] ${l.tag?l.tag+': ':''}${l.message}`).join('\n');
}
async function cmd(entity_id, service, data={}){
  await fetch('/api/command',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({entity_id, service, data:{entity_id, ...data}})});
  refresh();
}
refresh(); setInterval(refresh, __POLL_MS__);
</script>
</body>
</html>"""


@app.route("/")
def index():
    return Response(INDEX_HTML.replace("__POLL_MS__", str(POLL_MS)).replace("__READ_ONLY__", "true" if READ_ONLY else "false"), mimetype="text/html")


@app.route("/api/state")
def api_state():
    with _lock:
        snap = {
            "conn": dict(_conn),
            "device": dict(_device),
            "entities": dict(_entities),
            "last_command": dict(_last_command),
            "logs": list(_logs),
            "events": list(_events),
            "last_update": time.strftime("%H:%M:%S"),
        }
    return jsonify(snap)


@app.route("/api/command", methods=["POST"])
def api_command():
    if READ_ONLY:
        return jsonify({"error": "read-only mode (ui.read_only: true)"}), 403
    body = request.get_json(force=True)
    entity_id = body["entity_id"]
    service = body["service"]
    data = body.get("data", {})

    async def run():
        import aioesphomeapi
        client = aioesphomeapi.APIClient(
            host=LAMP_HOST, port=LAMP_PORT, password=None, noise_psk=API_KEY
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
    atexit.register(lambda: PID_PATH.unlink(missing_ok=True))
    print(f"Lamp Remote: http://{LISTEN_HOST}:{LISTEN_PORT}  (lamp: {LAMP_HOST}:{LAMP_PORT}, PID {os.getpid()})")
    app.run(host=LISTEN_HOST, port=LISTEN_PORT, debug=False)
