# Lamp Remote (concept)

Helper app for a Linux desktop (developed on Debian/XFCE): polls the lamp over the encrypted ESPHome Native API (TCP 6053, 32-byte key) and shows its entities near-real-time in a local browser. Additionally remote control: switch light/laser/motor/switches, set brightness and motor speed.

## Why

- Quick status view of the lamp without Home Assistant and without the Android app (e.g. for diagnostics, development, the USB-C button investigation).
- Direct service calls to test entities during firmware development (e.g. watch button reactions live).

## Architecture (sketch)

- Python 3 on the desktop, packages: `aioesphomeapi`, `flask`, `pyyaml`.
- Background thread: `APIClient(host, port, noise_psk=api_key)`, `connect()`, `device_info()`, `list_entities()`, `subscribe_states()`; reconnect with backoff.
- Web server bound to `127.0.0.1` only: `GET /api/state` (snapshot of all entities, UI polls every 500 ms), `POST /api/command` (ESPHome service call, e.g. `light.turn_on` with `brightness`, `fan.set_speed`).
- Config `config.local.yaml` next to the app (git-ignored, never committed), resolved via `Path(__file__).parent` so the app starts from any working directory. Keys: `lamp.host`, `lamp.port`, `lamp.api_key` (base64, 32 bytes; validated at startup), `ui.host`, `ui.port`, `ui.poll_ms`, `ui.read_only` (default `false`; when `true`, controls are hidden and `POST /api/command` answers 403). Nothing is hardcoded. The file is optional: on first start (file missing) the web UI shows a one-time setup form (host/port/API key, like the connect screen in the Android app); saving validates the input (rules from `Endpoint.kt`: host syntax, port 1..65535, key = base64 of exactly 32 non-zero bytes), writes `config.local.yaml` with mode 600 via `POST /api/setup` (409 once the file exists) and connects immediately. `GET /api/state` exposes `setup_required` and the target host/port, never the key.

## Security

- The API key lives only in the local, git-ignored `config.local.yaml`, written with mode 600; it is never logged and never sent to the UI (`/api/state` carries only host/port).
- On the laptop, file permissions are the at-rest protection for the key; the Android Keystore/AES-GCM encryption of `DeviceStore` is deliberately NOT transferred 1:1 to the web app (no keystore on a desktop browser app; mode 600 + git-ignore is the sensible adaptation here).
- The web UI binds to `127.0.0.1` only (configurable, default local); no access from the network.
- No credentials in logs or in the repo.

## Decisions (2026-12-29)

| Topic | Decision |
| --- | --- |
| Target device | Debian desktop with XFCE |
| Start | manual via terminal or desktop icon (no autostart, no kiosk) |
| Display | normal browser window on the XFCE desktop, no fullscreen |
| Scope | one lamp first (Evolve, fixed host in the config); multiple lamps later |
| Features | active remote control: live view plus switching (light/laser/motor/switches, brightness, speed) |
| API access | ESPHome Native API, TCP 6053, 32-byte key as `noise_psk` |
| Network | web UI binds `127.0.0.1` only, no external access |
| Config | YAML file (`config.local.yaml`) next to the app, git-ignored, mode 600; optional - on first start a setup form in the web UI creates it; nothing hardcoded |
| Portability | app runs from any working directory (config path resolved relative to the app) |
| Desktop starter/icons | later, deliberately not part of the concept yet |

## Behavior derived from the Android app (Bliss Lite)

Source: [Tooelite/blisslight-evolve-esphome-android](https://github.com/Tooelite/blisslight-evolve-esphome-android) (`EspHomeLink.kt`, `EspHomeSession.kt`, `LampViewModel.kt`, `LampEntities.kt`, `LampUiState.kt`). Only the points relevant for Lamp Remote, with restraint (no overengineering):

### Reconnect behavior (adopted)

- Exponential backoff: start 1 s, doubling, cap at 16 s; reset to 1 s after a stable connection (`scheduleReconnect()` in LampViewModel).
- Keepalive: ping every 20 s over the open session (`EspHomeLink.observe`), so dead connections are detected.
- Connect timeout: 5 s.
- Status distinction in the UI: connected / connecting / reconnecting (with current backoff) instead of only binary.

### Presentation (adopted)

- Group entities by function, not as a raw list: output mapping NEBULA / LASER / MOTOR with expected object-ids (`rgb_light`, `star_laser`, `star_motor`; label = display name).
- Cable button as its own prominent status (pressed/released, with timestamp of the last change) plus an event log of all state transitions recorded server-side with timestamps (so even a press shorter than the UI poll interval is not lost) - directly usable for the USB-C button investigation in the [emulator roadmap](evolve/emulator-roadmap.md). The API pushes state changes via `subscribe_states`; the UI poll only refreshes the view.
- Command feedback in the UI (success/failure of a service call visible), not fire-and-forget.
- Full raw data per entity (every field the API sends, all attributes as key/value, unfiltered), all `device_info` fields, a collapsible raw JSON dump of the complete state, and a device log stream (`subscribe_logs`) - for diagnosis while the physical button signal path is still unknown. Note: the native API does not expose pin numbers; it exposes every entity with state and attributes. Pin mapping is answered by the CBU datasheet plus a diagnostic firmware that registers candidate GPIOs as binary_sensors (see emulator roadmap).
- Device identity (name, ESPHome version, MAC from `device_info`) to confirm the right lamp was reached.

### Deliberately not adopted

- mDNS discovery, scenes, timers, demo mode, identity flow with "forget device" - Lamp Remote has a fixed host + key from the config.
- `DeviceStore`'s Android-Keystore/AES-GCM encryption of the stored key - not transferable 1:1 to a desktop web app; on the laptop the key sits in a git-ignored file with mode 600 instead.
- FLAG_SECURE equivalent (Android screenshot protection) - not meaningful in a local browser.

## Scope / non-goals

- Not a replacement for the Android app (Bliss Lite) or Home Assistant; a pure developer/diagnostic tool.
- No changes to the lamp firmware; the app uses only the public ESPHome Native API.

## Code

Setup and usage are documented in the tool's own README: [`tools/lamp-remote/README.md`](../../tools/lamp-remote/README.md) (prerequisites, first-time setup incl. the setup form in the UI, config, start/stop, troubleshooting, smoke test).

The implementation lives in [`tools/lamp-remote/`](../../tools/lamp-remote/) in this repo: `app.py` (Flask + `aioesphomeapi`; background thread polls the ESPHome Native API with reconnect backoff and keepalive; no HTML in the Python code; `POST /api/setup` handles the first-run setup form and writes `config.local.yaml` mode 600), `templates/index.html` + `static/app.js` (UI: Bulma 1.0.4 dark theme + Alpine.js 3, one reactive state object the markup binds to, mirroring LampViewModel/LampUiState in the Android app; includes the first-run setup form, shown only while `config.local.yaml` is missing; vendor files pinned+sha256-verified in `vendor.lock`, fetched by `fetch-vendor.sh` so the runtime is fully offline), `start.sh`/`stop.sh` (`start.sh` also performs the setup portably: prefers app-local `.venv/bin/python`, else detects `python3`/`python`, creates or reuses `.venv`, installs `requirements.txt`, fetches vendor files; the config is not its business - a missing `config.local.yaml` is handled by the app via the setup form in the UI), `requirements.txt`, and its own README with first-time setup and usage. Single instance: `start.sh` guards with `flock` + pid file and releases the guard `flock` before spawning the app (the app must be able to take the lock itself; an inherited fd would count as a separate lock holder for `flock`), `app.py` itself holds an exclusive lock on `lamp-remote.lock` and writes `lamp-remote.pid` plus the UI URL to `lamp-remote.url`, which `start.sh` prints as a clickable `Open in the browser: http://…` line. Config only local in `config.local.yaml` (excluded via `tools/lamp-remote/.gitignore`), nothing hardcoded; the app is portable and starts from any directory.

## Open points / outlook

- Packaging as a system-integrated installer (`.deb` with XFCE menu entry, launcher in `/usr/bin`, writable state under `~/.local/share/lamp-remote`) was discussed on 2026-12-29 and deliberately postponed until the app is final (first real run on the laptop is still pending). Until then, installation is the git clone + `./start.sh` workflow. Decision owner: the user.
- Multiple lamps (Evolve + later SK20) selectable via a config profile.
- Group/label entities per model (Evolve: Star Light/Star Laser/Star Motor; SK20: SK20 Light/Laser/Motor).
- Optional: multiple lamps selectable via config profile (implemented later; `ui.read_only` already exists as a per-run switch).

[Evolve overview](evolve/overview.md) · [Emulator](evolve/emulator.md) · [Emulator roadmap](evolve/emulator-roadmap.md)
