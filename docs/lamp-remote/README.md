# Lamp Remote (Konzept)

Hilfsapp fuer den Debian-Laptop: pollt die Lampe staendig ueber die verschluesselte ESPHome Native API (TCP 6053, 32-Byte-Key) und zeigt Entities nahezu in Echtzeit im Browser an (localhost). Zusaetzlich Fernbedienung: Licht/Laser/Motor/Switches schalten, Helligkeit und Motor-Speed stellen.

## Warum

- Schnelles Lagebild der Lampe ohne Home Assistant und ohne die Android-App (z. B. fuer Diagnose, Entwicklung, USB-C-Button-Untersuchung).
- Direkte Service-Calls zum Testen von Entities waehrend der Firmware-Entwicklung (z. B. Button-Reaktion live verfolgen).

## Architektur (Skizze)

- Python 3 auf dem Debian-Laptop, Pakete: `aioesphomeapi`, `flask`, `pyyaml`.
- Hintergrund-Thread: `APIClient(host, port, noise_psk=api_key)`, `connect()`, `device_info()`, `list_entities()`, `subscribe_states()`; Reconnect mit Backoff.
- Webserver auf `127.0.0.1` nur lokal: `GET /api/state` (Snapshot aller Entities, UI pollt alle 500 ms), `POST /api/command` (ESPHome-Service-Call, z. B. `light.turn_on` mit `brightness`, `fan.set_speed`).
- Config `config.local.yaml` neben der App (git-ignored, nie im Repo), per `Path(__file__).parent` aufgeloest, damit die App aus jedem Verzeichnis startet. Keys: `lamp.host`, `lamp.port`, `lamp.api_key` (base64, 32 Bytes; wird beim Start validiert), `ui.host`, `ui.port`, `ui.poll_ms`. Keine Werte sind hartcodiert.

## Sicherheit

- API-Key liegt ausschliesslich in der lokalen, git-ignored Config-Datei; wird nie geloggt.
- Web-UI bindet nur an `127.0.0.1` (konfigurierbar, Default lokal); kein Zugriff aus dem Netz.
- Keine Credentials in Logs oder im Repo.

## Offene Punkte / Ausblick

- Mehrere Lampen (Evolve + spaeter SK20) ueber ein Config-Profil waehlbar.
- Entitaeten gruppieren/benennen je Modell (Evolve: Star Light/Star Laser/Star Motor; SK20: SK20 Light/Laser/Motor).
- Button-Events live loggen (hilfreich fuer die USB-C-Button-Untersuchung in der [Emulator-Roadmap](evolve/emulator-roadmap.md)).
- Optional: read-only Modus (nur Anzeige, keine Service-Calls).


## Eckdaten (Interview 2026-12-29)

Zielgeraet: Debian-Desktop mit XFCE.

| Eckdatum | Festlegung |
| --- | --- |
| Start | manuell per Terminal oder Desktop-Icon (kein Autostart, kein Kiosk) |
| Anzeige | normales Browser-Fenster auf dem XFCE-Desktop, kein Vollbild |
| Zielgeraet | erst eine Lampe (Evolve, fester Host in der Config); Mehrere Lampen spaeter |
| Umfang | Fernbedienung aktiv: Live-Anzeige plus Schalten (Licht/Laser/Motor/Switches, Helligkeit, Speed) |
| API-Zugriff | ESPHome Native API, TCP 6053, 32-Byte-Key als `noise_psk` |
| Netz | Web-UI bindet nur `127.0.0.1`, kein externer Zugriff |
| Config | YAML-Datei (`config.local.yaml`) neben der App, git-ignored; nichts hartcodiert |
| Portabilitaet | App laeuft aus jedem Arbeitsverzeichnis (Config-Pfad wird relativ zur App aufgeloest) |
| Desktop-Starter/Icons | spaeter, bewusst noch nicht Teil des Konzepts |

## Bedienung

- Start/Stop ueber zwei kleine Shell-Skripte neben der App: `./start.sh` startet `app.py` im Hintergrund (PID in `lamp-remote.pid`), `./stop.sh` stoppt ueber die PID-Datei. Beide sind aus jedem Verzeichnis aufrufbar. Keine manuellen Befehle noetig; Desktop-Icon/Starter ist als spaeterer Schritt vorgesehen.
- Kein Overengineering beim Start: startet die App nur, wenn `config.local.yaml` korrekt ist, sonst bricht sie mit klarer Fehlermeldung ab. Keine zusaetzlichen Filesystem- oder Umgebungschecks in den Skripten.
- Webserver/Anzeige: Flask (kein zusaetzliches UI-Framework, vanilla JS mit `fetch()`-Polling als einzigem "AJAX"), bindet nur `127.0.0.1`, Default-Port `ui.port: 8080` (in der YAML aenderbar). Browser oeffnet `http://127.0.0.1:<ui.port>`; kein Autostart des Browsers, kein Kiosk.
- Preflight im `start.sh` (portabler Start): prueft `python3` und die Pakete `aioesphomeapi`, `flask`, `pyyaml`; ein vorhandener `.venv` neben der App wird automatisch verwendet. Sonst klare Fehlermeldung und Abbruch - die App startet nur bei korrekter `config.local.yaml`.

## Abgrenzung

- Kein Ersatz fuer die Android-App (Bliss Lite) und fuer Home Assistant; reines Entwickler-/Diagnose-Werkzeug.
- Keine Aenderung an der Lampen-Firmware; die App nutzt ausschliesslich die oeffentliche ESPHome Native API.

[Evolve Uebersicht](evolve/overview.md) · [Emulator](evolve/emulator.md) · [Emulator-Roadmap](evolve/emulator-roadmap.md)
