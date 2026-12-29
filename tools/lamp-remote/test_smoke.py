#!/usr/bin/env python3
"""
Smoke test for app.py - runs without the lamp and without third-party packages.

flask, yaml and aioesphomeapi are stubbed, so the test works with a plain
python3: it loads app.py into a temp directory with a test config.local.yaml
(JSON is valid YAML) and verifies config loading, entity grouping, the
server-side event log, the index page, the command endpoint, the read-only
mode, the reconnect backoff, the single-instance lock (a second app.py
process must refuse to start) and the UI split (templates/index.html rendered
with the config injected, controls in static/app.js).

Run from tools/lamp-remote/:  python3 test_smoke.py
"""

import base64
import importlib.util
import json
import os
import shutil
import subprocess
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


def _fake_url_for(endpoint, filename=None):
    return "/" + endpoint + "/" + (filename or "")


def _fake_render_template(template_name, **ctx):
    """Minimal Jinja stand-in: read templates/<name> and replace {{ expr }}.
    Supports {{ poll_ms }} / {{ read_only }} and
    {{ url_for('static', filename='...') }} - that is all index.html uses."""
    import re
    path = Path(fake_flask.TEMPLATE_DIR) / template_name
    html = path.read_text(encoding="utf-8")

    def repl(m):
        expr = m.group(1).strip()
        if expr.startswith("url_for("):
            fn = expr.split("filename='")[1].rstrip("')")
            return _fake_url_for("static", fn)
        return str(ctx[expr])

    return re.sub(r"\{\{\s*(.*?)\s*\}\}", repl, html)


fake_flask = types.ModuleType("flask")
fake_flask.Flask = _FakeFlask
fake_flask.jsonify = lambda obj=None, **kw: obj if obj is not None else kw
fake_flask.request = _FakeRequest
fake_flask.Response = _FakeResponse
fake_flask.url_for = _fake_url_for
fake_flask.render_template = _fake_render_template
fake_flask.TEMPLATE_DIR = None

fake_yaml = types.ModuleType("yaml")
fake_yaml.safe_load = json.loads  # the test config is written as JSON, which is valid YAML


class _FakeAPIClient:
    """Working fake lamp: connect succeeds, three entities, services recorded."""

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


class _FailAPIClient:
    """Fake lamp that never connects, to exercise the reconnect backoff."""

    def __init__(self, host, port, password=None, noise_psk=None):
        pass

    async def connect(self):
        raise ConnectionError("no lamp in test")


fake_aio = types.ModuleType("aioesphomeapi")
fake_aio.APIClient = _FakeAPIClient


# --- helpers ---------------------------------------------------------------

_counter = [0]


def load_app(ui_cfg, client_cls):
    """Load app.py fresh into a temp dir (with templates/ and static/ copied
    alongside, as in the real repo) with the given ui config and fake client."""
    tmp = Path(tempfile.mkdtemp())
    shutil.copy(APP_SRC, tmp / "app.py")
    shutil.copytree(APP_SRC.parent / "templates", tmp / "templates")
    shutil.copytree(APP_SRC.parent / "static", tmp / "static")
    fake_flask.TEMPLATE_DIR = tmp / "templates"
    key = base64.b64encode(b"\x01" * 32).decode()
    cfg = {"lamp": {"host": "192.0.2.1", "port": 6053, "api_key": key}, "ui": ui_cfg}
    (tmp / "config.local.yaml").write_text(json.dumps(cfg), encoding="utf-8")
    fake_aio.APIClient = client_cls
    _counter[0] += 1
    name = f"lamp_remote_app_{_counter[0]}"
    spec = importlib.util.spec_from_file_location(name, tmp / "app.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, tmp


def wait_for(predicate, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


# --- tests -----------------------------------------------------------------

def test_basic():
    app, tmp = load_app({"host": "127.0.0.1", "port": 8080, "poll_ms": 500}, _FakeAPIClient)
    assert wait_for(lambda: app._conn["status"] == "connected"), "api loop did not connect"
    assert app._device["name"] == "galaxy-evolve-lamp-01"
    assert app._device["mac"] == "AA:BB:CC:DD:EE:FF"
    assert app.READ_ONLY is False

    state = app.api_state()
    for k in ("conn", "device", "entities", "last_command", "logs", "events", "last_update"):
        assert k in state, f"missing key in /api/state: {k}"
    ents = state["entities"]
    groups = {e["object_id"]: e["group"] for e in ents.values()}
    assert groups == {"rgbw_light": "nebula", "star_button": "button", "motor": "motor"}, groups
    assert ents[1]["attrs"]["brightness"] == 128
    assert "updated" in ents[1]

    # server-side event log: simulate a button press (off -> on)
    n_before = len(app._events)
    app._store(SimpleNamespace(key=2, type="binary_sensor", object_id="star_button", name="Star Button",
                                raw_state=SimpleNamespace(state="on", attributes={})))
    assert len(app._events) == n_before + 1, "no event recorded"
    ev = app._events[-1]
    assert ev["from"] == "off" and ev["to"] == "on" and ev["name"] == "Star Button", ev

    # index page: real template rendered with config injected as data attributes,
    # referencing the vendored Bulma/Alpine assets
    body = app.index()
    assert isinstance(body, str) and "INDEX_HTML" not in body
    assert 'data-poll-ms="500"' in body, body[:200]
    assert 'data-read-only="false"' in body
    assert "vendor/bulma.min.css" in body and "vendor/alpine.cdn.min.js" in body
    assert "static/app.js" in body and "x-data=\"lampRemote()\"" in body

    # controls live in the template (service calls) + Alpine component
    # (static/app.js), guarded by readOnly
    js = (tmp / "static" / "app.js").read_text(encoding="utf-8")
    for needle in ("if (this.readOnly) return", "entityId(e)", "/api/command", "/api/state"):
        assert needle in js, f"missing in static/app.js: {needle}"
    assert 'light.turn_on' in body and 'fan.set_speed' in body and 'switch.turn_off' in body, \
        "service calls missing in templates/index.html"

    # command endpoint accepts and executes via the (fake) API client
    _FakeRequest._json = {"entity_id": "light.rgbw_light", "service": "light.turn_on",
                          "data": {"brightness": 200}}
    assert app.api_command() == {"accepted": True}
    assert wait_for(lambda: app._last_command["ok"] is True), app._last_command
    assert app._last_command["service"] == "light.turn_on"
    print("test_basic OK  (groups:", groups, "| last event:", ev, ")")


def test_read_only():
    app, tmp = load_app({"host": "127.0.0.1", "port": 8080, "poll_ms": 500, "read_only": True},
                        _FakeAPIClient)
    assert app.READ_ONLY is True
    assert wait_for(lambda: app._conn["status"] == "connected")
    body = app.index()
    assert 'data-read-only="true"' in body, "read-only flag not injected into template"
    template = (tmp / "templates" / "index.html").read_text(encoding="utf-8")
    assert "!readOnly" in template, "controls in template must be guarded by readOnly"
    _FakeRequest._json = {"entity_id": "light.rgbw_light", "service": "light.turn_on", "data": {}}
    out = app.api_command()
    assert isinstance(out, tuple) and out[1] == 403, out
    print("test_read_only OK  (command rejected with 403, controls hidden)")


def test_backoff():
    app, _ = load_app({"host": "127.0.0.1", "port": 8080, "poll_ms": 500}, _FailAPIClient)
    seen = []
    deadline = time.time() + 8
    while time.time() < deadline:
        c = app._conn
        if c["status"] == "reconnecting" and (not seen or seen[-1] != c["next_retry_in"]):
            seen.append(c["next_retry_in"])
        if len(seen) >= 3:
            break
        time.sleep(0.01)
    # backoff doubles from 1.0 s: 1.0 -> 2.0 -> 4.0 (cap 16.0)
    assert seen[:3] == [1.0, 2.0, 4.0], seen
    print("test_backoff OK  (next_retry_in sequence:", seen[:3], "...)")


def test_single_instance():
    """Run app.py as a real subprocess twice: the second instance must refuse
    to start (lock file held), and the app must write the pid file itself."""
    tmp = Path(tempfile.mkdtemp())
    shutil.copy(APP_SRC, tmp / "app.py")
    key = base64.b64encode(b"\x01" * 32).decode()
    cfg = {"lamp": {"host": "192.0.2.1", "port": 6053, "api_key": key},
           "ui": {"host": "127.0.0.1", "port": 18080, "poll_ms": 500}}
    (tmp / "config.local.yaml").write_text(json.dumps(cfg), encoding="utf-8")
    stubs = tmp / "stubs"
    stubs.mkdir()
    (stubs / "yaml.py").write_text("import json\nsafe_load = json.loads\n", encoding="utf-8")
    (stubs / "aioesphomeapi.py").write_text(
        "class APIClient:\n"
        "    def __init__(self, **kw): pass\n"
        "    async def connect(self): raise ConnectionError('no lamp in test')\n",
        encoding="utf-8")
    (stubs / "flask.py").write_text(
        "import time\n"
        "class Flask:\n"
        "    def __init__(self, name): pass\n"
        "    def route(self, *a, **k):\n"
        "        return lambda fn: fn\n"
        "    def run(self, **kw): time.sleep(60)\n"
        "def jsonify(o=None, **kw): return o if o is not None else kw\n"
        "def render_template(name, **ctx): return ''\n"
        "def url_for(endpoint, filename=None): return '/' + endpoint + '/' + (filename or '')\n"
        "class _Req:\n"
        "    @staticmethod\n"
        "    def get_json(force=False): return {}\n"
        "request = _Req()\n"
        "class Response:\n"
        "    def __init__(self, body, mimetype=None): self.body = body\n",
        encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(stubs))
    p1 = subprocess.Popen([sys.executable, "app.py"], cwd=tmp, env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        assert wait_for(lambda: (tmp / "lamp-remote.pid").exists()
                        and (tmp / "lamp-remote.lock").exists()), "app did not write pid/lock files"
        pid1 = int((tmp / "lamp-remote.pid").read_text().strip())
        assert pid1 == p1.pid, (pid1, p1.pid)
        p2 = subprocess.run([sys.executable, "app.py"], cwd=tmp, env=env,
                            capture_output=True, text=True, timeout=15)
        assert p2.returncode != 0, "second instance was not refused: %r" % p2
        assert "already running" in (p2.stdout + p2.stderr), (p2.stdout, p2.stderr)
        assert p1.poll() is None, "first instance died"
    finally:
        p1.terminate()
        p1.wait(timeout=10)
    print("test_single_instance OK  (second start refused with lock message, pid file written by the app)")


def main():
    sys.modules["flask"] = fake_flask
    sys.modules["yaml"] = fake_yaml
    sys.modules["aioesphomeapi"] = fake_aio
    test_basic()
    test_read_only()
    test_backoff()
    test_single_instance()
    print("SMOKE TEST OK - all 4 tests passed")


if __name__ == "__main__":
    main()
