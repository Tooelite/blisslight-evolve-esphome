#!/usr/bin/env python3
"""
Smoke test for app.py - runs without the lamp and without third-party packages.

flask, yaml and aioesphomeapi are stubbed, so the test works with a plain
python3: it loads app.py into a temp directory with a test config.local.yaml
(JSON is valid YAML) and verifies config loading, entity grouping, the
server-side event log, the index page and the command endpoint.

Run from tools/lamp-remote/:  python3 test_smoke.py
"""

import base64
import importlib.util
import json
import shutil
import sys
import tempfile
import time
import types
from pathlib import Path
from types import SimpleNamespace

APP_SRC = Path(__file__).resolve().parent / "app.py"


# --- stubs for third-party modules ----------------------------------------

class _FakeRequest:
    _json = None

    @staticmethod
    def get_json(force=False):
        return _FakeRequest._json


class _FakeResponse:
    def __init__(self, body, mimetype=None):
        self.body = body
        self.mimetype = mimetype


class _FakeFlask:
    def __init__(self, name):
        self.name = name
        self.routes = {}

    def route(self, rule, methods=None):
        def deco(fn):
            self.routes[rule] = fn
            return fn
        return deco

    def run(self, **kwargs):
        pass


fake_flask = types.ModuleType("flask")
fake_flask.Flask = _FakeFlask
fake_flask.jsonify = lambda obj=None, **kw: obj if obj is not None else kw
fake_flask.request = _FakeRequest
fake_flask.Response = _FakeResponse

fake_yaml = types.ModuleType("yaml")
fake_yaml.safe_load = json.loads  # the test config is written as JSON, which is valid YAML


class _FakeAPIClient:
    def __init__(self, host, port, password=None, noise_psk=None):
        self.host, self.port, self.noise_psk = host, port, noise_psk
        self.services = []

    async def connect(self):
        return None

    async def disconnect(self):
        return None

    async def device_info(self):
        return SimpleNamespace(name="galaxy-evolve-lamp-01", mac_address="AA:BB:CC:DD:EE:FF",
                               esphome_version="2026.12.0", compilation_time="2026-12-20 10:00:00",
                               project_name="esphome", project_version="1.0")

    async def list_entities(self):
        return [
            SimpleNamespace(key=1, type="light", object_id="rgbw_light", name="rgb Light",
                            raw_state=SimpleNamespace(state="off", attributes={"brightness": 128})),
            SimpleNamespace(key=2, type="binary_sensor", object_id="star_button", name="Star Button",
                            raw_state=SimpleNamespace(state="off", attributes={})),
            SimpleNamespace(key=3, type="fan", object_id="motor", name="Star Motor",
                            raw_state=SimpleNamespace(state="off", attributes={"percentage": 0})),
        ]

    def subscribe_states(self, cb):
        self._states_cb = cb

    def subscribe_logs(self, cb):
        pass

    async def execute_service(self, service, data):
        self.services.append((service, data))


fake_aio = types.ModuleType("aioesphomeapi")
fake_aio.APIClient = _FakeAPIClient


# --- test ------------------------------------------------------------------

def main():
    tmp = Path(tempfile.mkdtemp())
    shutil.copy(APP_SRC, tmp / "app.py")
    key = base64.b64encode(b"\x01" * 32).decode()
    cfg = {"lamp": {"host": "192.0.2.1", "port": 6053, "api_key": key},
           "ui": {"host": "127.0.0.1", "port": 8080, "poll_ms": 500}}
    (tmp / "config.local.yaml").write_text(json.dumps(cfg), encoding="utf-8")

    sys.modules["flask"] = fake_flask
    sys.modules["yaml"] = fake_yaml
    sys.modules["aioesphomeapi"] = fake_aio

    spec = importlib.util.spec_from_file_location("lamp_remote_app", tmp / "app.py")
    app = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(app)

    # the background api_loop should connect with the fake client and list entities
    deadline = time.time() + 5
    while time.time() < deadline and app._conn["status"] != "connected":
        time.sleep(0.05)
    assert app._conn["status"] == "connected", "api loop did not connect"
    assert app._device["name"] == "galaxy-evolve-lamp-01"
    assert app._device["mac"] == "AA:BB:CC:DD:EE:FF"

    state = app.api_state()
    for k in ("conn", "device", "entities", "last_command", "logs", "events", "last_update"):
        assert k in state, f"missing key in /api/state: {k}"
    ents = state["entities"]
    groups = {e["object_id"]: e["group"] for e in ents.values()}
    assert groups["rgbw_light"] == "nebula", groups
    assert groups["star_button"] == "button", groups
    assert groups["motor"] == "motor", groups
    assert ents[1]["attrs"]["brightness"] == 128
    assert "updated" in ents[1]

    # server-side event log: simulate a button press (off -> on)
    n_before = len(app._events)
    app._store(SimpleNamespace(key=2, type="binary_sensor", object_id="star_button", name="Star Button",
                                raw_state=SimpleNamespace(state="on", attributes={})))
    assert len(app._events) == n_before + 1, "no event recorded"
    ev = app._events[-1]
    assert ev["from"] == "off" and ev["to"] == "on" and ev["name"] == "Star Button", ev

    # index page renders the poll interval
    resp = app.index()
    body = resp.body if hasattr(resp, "body") else resp.get_data(as_text=True)
    assert "__POLL_MS__" not in body and "500" in body

    # command endpoint accepts and executes via the (fake) API client
    _FakeRequest._json = {"entity_id": "light.rgbw_light", "service": "light.turn_on",
                          "data": {"brightness": 200}}
    out = app.api_command()
    assert out == {"accepted": True}
    deadline = time.time() + 5
    while time.time() < deadline and app._last_command["ok"] is None:
        time.sleep(0.05)
    assert app._last_command["ok"] is True, app._last_command
    assert app._last_command["service"] == "light.turn_on"

    print("SMOKE TEST OK")
    print("routes:", sorted(app.app.routes))
    print("groups:", groups)
    print("last event:", ev)


if __name__ == "__main__":
    main()
