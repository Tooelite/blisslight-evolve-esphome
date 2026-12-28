# Lamp Remote

Helper app for a Linux desktop (developed on Debian/XFCE): polls the BlissLights Evolve lamp over the encrypted ESPHome Native API (TCP 6053, 32-byte key) and shows its entities near-real-time in the local browser; including remote control (light/laser/motor/switches, brightness, motor speed).

Concept and decisions: [docs/lamp-remote/README.md](../../docs/lamp-remote/README.md)

## First-time setup

```bash
cd tools/lamp-remote
python3 -m venv .venv        # optional; start.sh picks up an existing .venv automatically
. .venv/bin/activate
pip install -r requirements.txt
```

Create the config: `config.local.yaml` next to `app.py` (git-ignored, never lands in the repo):

```yaml
lamp:
  host: 192.168.x.x          # lamp IP on the WLAN
  port: 6053
  api_key: "<32-byte key, base64 - value of api.encryption.key in the ESPHome YAML>"
ui:
  host: 127.0.0.1            # bind web UI locally only
  port: 8080
  poll_ms: 500
```

## Start / Stop

```bash
./start.sh   # preflight (python3 + packages), starts app.py in the background, PID in lamp-remote.pid
./stop.sh    # stops via the PID file
```

Then open the browser at `http://127.0.0.1:8080` (port per `ui.port`). Log: `lamp-remote.log`.

The UI shows all entities grouped by function, each card with its full raw fields (all attributes as key/value, unfiltered), the complete device info, below the cards an event log of all state transitions (recorded server-side with timestamps, so even a press shorter than the poll interval is captured) for USB-C button diagnosis, a collapsible raw JSON dump of the complete state, and a device log stream (only if `logger` is enabled in the firmware YAML).

The app starts only with a valid `config.local.yaml` and otherwise aborts with a clear error message (see `lamp-remote.log`). Nothing is hardcoded; the app is portable and starts from any working directory.
