# Lamp Remote

Helper app for a Linux desktop (developed on Debian/XFCE): polls the BlissLights Evolve lamp over the encrypted ESPHome Native API (TCP 6053, 32-byte key) and shows its entities near-real-time in the local browser; including remote control (light/laser/motor/switches, brightness, motor speed).

Concept and decisions: [docs/lamp-remote/README.md](../../docs/lamp-remote/README.md)

## Prerequisites (Debian/Ubuntu laptop)

- `git` and network access for the **first setup only**. Afterwards the app runs fully offline.
- `python3` is detected by `start.sh` automatically, and the Python packages from `requirements.txt` are installed by `start.sh` itself - no manual `pip install`. If system `python3`/`pip` are missing or too old, `start.sh` aborts with the exact `sudo apt install ...` command to run.
- The lamp reachable from the laptop in the same WLAN. You need its **IP** (e.g. from the router or the ESPHome logs) and the **API key**: the value of `api.encryption.key` from the lamp's ESPHome YAML (32 bytes, base64-encoded).

## First-time setup

```bash
git clone https://github.com/Tooelite/blisslight-evolve-esphome.git
cd blisslight-evolve-esphome/tools/lamp-remote
chmod +x start.sh stop.sh fetch-vendor.sh   # only needed if the exec bit was lost (e.g. zip download)
./start.sh                                 # detects python, installs packages, fetches vendor files, starts
```

Then open `http://127.0.0.1:8080`. On first start (no `config.local.yaml` yet) the UI shows a **setup form** (like the connect screen in the Android app): lamp host, port and API key. "Save and connect" validates the input (host syntax, port 1..65535, key = base64 of exactly 32 bytes, mirroring `Endpoint.kt` in the Android app), writes `config.local.yaml` with mode 600 (git-ignored, never lands in the repo) and connects immediately. The form is only offered while `config.local.yaml` does not exist; deleting the file brings it back. The API key is never sent back to the UI (`/api/state` exposes only the target host/port).

Manual alternative instead of the setup form: `cp config.example.yaml config.local.yaml` and fill in the values:

```yaml
lamp:
  host: 192.168.x.x          # IP of the lamp in the WLAN (router / ESPHome logs)
  port: 6053                 # ESPHome Native API, TCP
  api_key: "..."             # api.encryption.key from the lamp's ESPHome YAML (32 bytes, base64)
ui:
  host: 127.0.0.1            # bind the web UI locally only
  port: 8080
  poll_ms: 500               # UI poll interval in ms
  read_only: false           # true = display only, commands rejected with 403
```

`start.sh` performs the whole setup itself, portably (no fixed paths, works from any working directory): it prefers an app-local `.venv/bin/python`, otherwise detects `python3`/`python` on the PATH and creates `.venv` with that interpreter (fallback if `python3-venv` is missing: `pip install --user`), installs `requirements.txt`, downloads the pinned frontend vendor files (Bulma CSS + Alpine.js) into `static/vendor/` via `fetch-vendor.sh` (sha256-verified against `vendor.lock`, network only needed when missing), and verifies that all packages are importable. `start.sh` does not touch the config at all: a missing `config.local.yaml` is handled by the app (setup form in the UI on first open), and a present but invalid config aborts the app at startup with a clear message in `lamp-remote.log`.

## Start / Stop

```bash
./start.sh   # python setup + vendor fetch + preflight + single-instance check, starts app.py in the background
./stop.sh    # stops via the PID file
```

On success `start.sh` prints the exact address to open, e.g. `Open in the browser: http://127.0.0.1:8080` (clickable in most terminals; host/port come from `ui.host`/`ui.port`, default `http://127.0.0.1:8080`). The app writes the same URL to `lamp-remote.url` next to `app.py` and logs it to `lamp-remote.log`.

Single instance: `start.sh` guards the start with `flock` on `lamp-remote.lock` (against concurrent starts) and checks `lamp-remote.pid` (against sequential ones); the guard lock is released before the app is spawned, because the app must be able to take the lock itself (an inherited fd would count as a separate lock holder for `flock`, so the app would exit with "already running" right at startup). The app itself takes an exclusive lock on `lamp-remote.lock` at startup and writes `lamp-remote.pid`, so a second `app.py` refuses to start even if the pid file was deleted; the UI port bind is the final guard.

If `pip install -r requirements.txt` fails (e.g. no network), `start.sh` aborts with a clear error before anything is started. The preflight then verifies that all packages are importable with the chosen interpreter and lists the missing ones if not; the app never starts half-installed.

The app starts with or without `config.local.yaml`: without it, the UI shows the setup form and the connection status stays "not configured" until the form is saved. A present but invalid config aborts the app at startup with a clear error message (see `lamp-remote.log`). Nothing is hardcoded; the app is portable and starts from any working directory.

## Troubleshooting

- `start.sh` aborts with an error: read the console output and `lamp-remote.log` (same directory) - config errors, pip failures and vendor hash mismatches are reported there.
- Setup form does not disappear / cannot save: `/api/setup` answers 409 once `config.local.yaml` exists - edit the file manually and restart (`./stop.sh && ./start.sh`); delete the file to get the setup form back.
- UI shows "not configured": no `config.local.yaml` yet - fill in the setup form (lamp host + API key).
- UI shows "reconnect in N s": the laptop cannot reach the lamp. Check `lamp.host`/`lamp.port`/`lamp.api_key` in `config.local.yaml` and `ping <lamp-ip>`; the UI shows the current reconnect backoff (1 s doubling up to 16 s, like the Android app).
- Update: `git pull` in the repo. Vendor files are cached in `static/vendor/` and only re-downloaded when missing or changed; `.venv` and installed packages are reused.
- The app is safe to stop and start repeatedly: `./stop.sh`, then `./start.sh`.

## UI

Bulma 1.0.4 (dark theme) + Alpine.js 3, both vendored offline into `static/vendor/` (pinned + sha256 in `vendor.lock`, fetched by `fetch-vendor.sh`). Markup in `templates/index.html`, reactive state and service calls in `static/app.js` - one state object the markup binds to, mirroring the Android app (LampViewModel/LampUiState). `app.py` itself contains no HTML anymore.

The UI shows all entities grouped by function (button first), each card with its full raw fields (all attributes as key/value, unfiltered), the complete device info, an event log of all state transitions (recorded server-side with timestamps, so even a press shorter than the poll interval is captured) for USB-C button diagnosis, a collapsible raw JSON dump of the complete state, and a device log stream (only if `logger` is enabled in the firmware YAML).

## Smoke test (no lamp needed)

```bash
python3 test_smoke.py
```

Runs without third-party packages (flask/yaml/aioesphomeapi are stubbed): verifies config loading, entity grouping, the server-side event log, the rendered index page (config injected, vendor assets referenced), the command endpoint, the read-only mode (403), the reconnect backoff (1 s -> 2 s -> 4 s ...), the single-instance lock (a second app.py process is refused), the first-run setup form (unconfigured start, `/api/setup` validation + save as mode 600 + 409 afterwards, connect after save, key never exposed in `/api/state`), and that `start.sh` no longer aborts when `config.local.yaml` is missing, prints the UI URL from `lamp-remote.url`, and releases its `flock` guard on `lamp-remote.lock` before spawning the app (regression test: otherwise the app cannot take the lock and dies with "already running" during startup).
