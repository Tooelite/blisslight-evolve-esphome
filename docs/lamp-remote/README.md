# Lamp Remote

Lamp Remote connects one Evolve projector to a browser on your Linux desktop. You can inspect ESPHome entities, follow button events and send commands without Home Assistant.

[Install and start Lamp Remote](../../tools/lamp-remote/README.md#first-time-setup) · [Configuration](#configuration) · [HTTP API](#http-api) · [Troubleshooting](../../tools/lamp-remote/README.md#troubleshooting)

## How updates reach the browser

1. **Projector → Python.** The server opens an encrypted ESPHome connection, reads device information and subscribes to state changes and logs.
2. **Python → browser.** The browser requests a snapshot from Flask every 500 ms by default. Changing this interval affects only the display.
3. **Browser → projector.** Each command runs in a worker using a separate ESPHome connection. The next snapshots include the latest command result.

The server checks the connection every 20 seconds by requesting device information. A connection attempt times out after 5 seconds. Retries start after 1 second and double up to 16 seconds.

### Checking the cable button

Open the event log and press the button once. Look for both the press and the release. The server keeps the last 200 state changes, so both can appear even if the display refreshed after you released the button.

The log can only show changes the firmware reported. To identify the physical signal, see the [Evolve cable and socket](../evolve/wiring.md#usb-c-power-cable-button-important).

## Configuration

The [setup form](../../tools/lamp-remote/README.md#first-time-setup) creates `config.local.yaml` beside `app.py`. To change a setting, edit the file and restart Lamp Remote. See the [example configuration](../../tools/lamp-remote/config.example.yaml).

### Projector

| Setting | Value |
| --- | --- |
| `lamp.host` | Hostname or IP address of the projector |
| `lamp.port` | ESPHome Native API port, usually `6053` |
| `lamp.api_key` | The value of `api.encryption.key` from the projector’s ESPHome configuration |

The key must decode from Base64 to exactly 32 bytes. Lamp Remote rejects an all-zero key. The local file stores the key in plain text. The setup form sets owner-only permissions (`0600`), and Git ignores the file.

### Browser

| Setting | Default | Effect |
| --- | --- | --- |
| `ui.host` | `127.0.0.1` | Keeps the web server accessible only on this computer |
| `ui.port` | `8080` | Port used by the browser |
| `ui.poll_ms` | `500` | Milliseconds between snapshot requests |
| `ui.read_only` | `false` | Set to `true` to hide controls and reject commands |

Keep the default loopback address. The web interface has no login.

## HTTP API

| Request | Purpose | Response |
| --- | --- | --- |
| `GET /api/state` | Read the current snapshot | Connection, device, entities, events, logs and latest command result |
| `POST /api/setup` | Save `host`, `port` and `api_key` on first use | `400` for invalid input, `409` if the file exists |
| `POST /api/command` | Submit `entity_id`, `service` and optional `data` | `403` in read-only mode, `409` if unconfigured |

The snapshot includes `setup_required` and the target host and port. It omits the configured API key.

A response of `{"accepted": true}` means the worker started. Check `last_command` for the outcome and the entity state for the reported change.

## Source files

- [app.py](../../tools/lamp-remote/app.py) handles the ESPHome connection, configuration and Flask routes.
- [index.html](../../tools/lamp-remote/templates/index.html) defines the page. [app.js](../../tools/lamp-remote/static/app.js) refreshes the display and sends requests.
- [requirements.txt](../../tools/lamp-remote/requirements.txt) lists the Python dependencies. [vendor.lock](../../tools/lamp-remote/vendor.lock) pins the local Bulma and Alpine.js assets.
