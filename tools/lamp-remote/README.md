# Lamp Remote

Use a local browser to check the Evolve’s connection, inspect button events and control the nebula, laser and motor.

[Settings and API reference](../../docs/lamp-remote/README.md) · [Troubleshooting](#troubleshooting)

## First-time setup

On Debian or Ubuntu, have Git, Python 3 and internet access available for installation. The computer must be able to reach the projector on the local network.

```bash
git clone https://github.com/Tooelite/blisslight-evolve-esphome.git
cd blisslight-evolve-esphome/tools/lamp-remote
./start.sh
```

The launcher prepares the Python environment, installs dependencies and verifies the browser assets. If an archive lost the executable permissions, run `chmod +x start.sh stop.sh fetch-vendor.sh` first.

1. Open the address printed by the launcher, usually [http://127.0.0.1:8080](http://127.0.0.1:8080).
2. Enter the projector’s hostname or IP address and ESPHome port (default `6053`).
3. Copy `api.encryption.key` from the projector’s ESPHome configuration into the API key field.
4. Select **Save and connect**. Check the device name and firmware version before using the controls.

The form appears only when `config.local.yaml` is missing. To configure the app manually, run `test -e config.local.yaml || install -m 600 config.example.yaml config.local.yaml`, then edit the [settings](../../docs/lamp-remote/README.md#configuration) before starting.

## Start / Stop

Run these commands from `tools/lamp-remote/`. Closing the browser leaves the server running.

| Task | Command |
| --- | --- |
| Start | `./start.sh` |
| Show the browser address | `cat lamp-remote.url` |
| Stop | `./stop.sh` |
| Apply configuration changes | `./stop.sh && ./start.sh` |

## UI

- **Monitor only.** Set `ui.read_only` to `true` in `config.local.yaml` and restart. Controls disappear and the server rejects commands.
- **Check the cable button.** Watch the event log for a press and release. A quick tap can appear there even if the button already shows released.
- **Inspect an entity.** Expand its attributes or open the raw JSON view. The device log stays empty when firmware logging is disabled.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Startup fails | Read the terminal output and `lamp-remote.log`. Check for missing Python packages or a failed download. |
| Already running | Open the address in `lamp-remote.url` or stop the existing instance. |
| Setup returns `409` | Edit the existing `config.local.yaml` and restart. |
| Not configured | Complete the setup form or check the host and key in the local file. |
| Reconnecting | Check the projector’s current IP, API port and encryption key. The browser can open even when the projector is offline. |

## Smoke test (no lamp needed)

```bash
python3 test_smoke.py
```

The tests cover setup, startup, locking, reconnect timing, event recording and read-only mode. They use stand-ins for the Python dependencies. A live connection and physical controls require a separate check with a projector.
