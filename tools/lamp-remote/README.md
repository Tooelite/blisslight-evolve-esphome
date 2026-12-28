# Lamp Remote

Hilfsapp fuer den Debian-Laptop (XFCE): pollt die BlissLights Evolve Lampe ueber die verschluesselte ESPHome Native API (TCP 6053, 32-Byte-Key) und zeigt Entities nahezu in Echtzeit im lokalen Browser an; inklusive Fernbedienung (Licht/Laser/Motor/Switches, Helligkeit, Motor-Speed).

Konzept und Eckdaten: [docs/lamp-remote/README.md](../../docs/lamp-remote/README.md)

## Erstinstallation

```bash
cd tools/lamp-remote
python3 -m venv .venv        # optional; start.sh verwendet einen vorhandenen .venv automatisch
. .venv/bin/activate
pip install -r requirements.txt
```

Config anlegen: `config.local.yaml` neben `app.py` (git-ignored, landet nie im Repo):

```yaml
lamp:
  host: 192.168.x.x          # IP der Lampe im WLAN
  port: 6053
  api_key: "<32-Byte-Key, base64 - Wert aus api.encryption.key der ESPHome-YAML>"
ui:
  host: 127.0.0.1            # Web-UI nur lokal
  port: 8080
  poll_ms: 500
```

## Start / Stop

```bash
./start.sh   # Preflight (python3 + Pakete), startet app.py im Hintergrund, PID in lamp-remote.pid
./stop.sh    # stoppt ueber die PID-Datei
```

Danach im Browser oeffnen: `http://127.0.0.1:8080` (Port siehe `ui.port`). Log: `lamp-remote.log`.

Die App startet nur bei korrekter `config.local.yaml` und bricht sonst mit klarer Fehlermeldung ab (siehe `lamp-remote.log`). Nichts ist hartcodiert; die App ist portabel und laeuft aus jedem Arbeitsverzeichnis.
