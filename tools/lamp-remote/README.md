# Lamp Remote

Helper app for a Linux desktop (developed on Debian/XFCE): polls the BlissLights Evolve lamp over the encrypted ESPHome Native API (TCP 6053, 32-byte key) and shows its entities near-real-time in the local browser; including remote control (light/laser/motor/switches, brightness, motor speed).

Concept and decisions: [docs/lamp-remote/README.md](../../docs/lamp-remote/README.md)

## First-time setup

```bash
cd tools/lamp-remote
cp config.example.yaml config.local.yaml   # then fill in the real values (see below)
./start.sh
```

`start.sh` performs the setup itself, portably (no fixed paths, works from any working directory): it prefers an app-local `.venv/bin/python`, otherwise detects `python3`/`python` on the PATH and creates `.venv` with that interpreter (fallback if `python3-venv` is missing: `pip install --user`), installs `requirements.txt`, downloads the pinned frontend vendor files (Bulma CSS + Alpine.js) into `static/vendor/` via `fetch-vendor.sh` (sha256-verified against `vendor.lock`, network only needed when missing), and verifies that all packages are importable. It also checks that `config.local.yaml` exists before starting. After setup the app runs fully offline.

Create the config: copy `config.example.yaml` to `config.local.yaml` next to `app.py` (git-ignored, never lands in the repo) and fill in the real values:

```yaml
lamp:
  host: 192.168.x.x          # lamp IP on the WLAN
  port: 6053
  api_key: "<32-byte key, base64 - value of api.encryption.key in the ESPHome YAML>"
ui:
  host: 127.0.0.1            # bind web UI locally only
  port: 8080
  poll_ms: 500
  read_only: false           # true = display only, commands rejected with 403
```

## Start / Stop

```bash
./start.sh   # python setup + vendor fetch + preflight + single-instance check, starts app.py in the background
./stop.sh    # stops via the PID file
```

Single instance: `start.sh` guards the start with `flock` on `lamp-remote.lock` (against concurrent starts) and checks `lamp-remote.pid` (against sequential ones). The app itself also takes an exclusive lock on `lamp-remote.lock` at startup and writes `lamp-remote.pid`, so a second `app.py` refuses to start even if the pid file was deleted; the UI port bind is the final guard.

Then open the browser at `http://127.0.0.1:8080` (port per `ui.port`). Log: `lamp-remote.log`.

If `pip install -r requirements.txt` fails (e.g. no network), `start.sh` aborts with a clear error before anything is started. The preflight then verifies that all packages are importable with the chosen interpreter and lists the missing ones if not; the app never starts half-installed.

## UI

Bulma 1.0.4 (dark theme) + Alpine.js 3, both vendored offline into `static/vendor/` (pinned + sha256 in `vendor.lock`, fetched by `fetch-vendor.sh`). Markup in `templates/index.html`, reactive state and service calls in `static/app.js` - one state object the markup binds to, mirroring the Android app (LampViewModel/LampUiState). `app.py` itself contains no HTML anymore.

The UI shows all entities grouped by function (button first), each card with its full raw fields (all attributes as key/value, unfiltered), the complete device info, an event log of all state transitions (recorded server-side with timestamps, so even a press shorter than the poll interval is captured) for USB-C button diagnosis, a collapsible raw JSON dump of the complete state, and a device log stream (only if `logger` is enabled in the firmware YAML).

The app starts only with a valid `config.local.yaml` and otherwise aborts with a clear error message (see `lamp-remote.log`). Nothing is hardcoded; the app is portable and starts from any working directory.

## Smoke test (no lamp needed)

```bash
python3 test_smoke.py
```

Runs without third-party packages (flask/yaml/aioesphomeapi are stubbed): verifies config loading, entity grouping, the server-side event log, the index page, the command endpoint, the read-only mode (403) and the reconnect backoff (1 s -> 2 s -> 4 s ...).
