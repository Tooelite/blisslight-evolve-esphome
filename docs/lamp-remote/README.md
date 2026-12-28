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

## Ableitungen aus der Android-App (Bliss Lite) - Verhalten und Aufteilung

Quelle: [Tooelite/blisslight-evolve-esphome-android](https://github.com/Tooelite/blisslight-evolve-esphome-android) (`EspHomeLink.kt`, `EspHomeSession.kt`, `LampViewModel.kt`, `LampEntities.kt`, `LampUiState.kt`). Nur die fuer Lamp Remote relevanten Punkte, mit Augenmass (kein Overengineering):

### Reconnect-Verhalten (uebernommen)

- Exponentieller Backoff: Start 1 s, verdoppeln, Deckel bei 16 s; nach 30 s stabiler Verbindung Reset auf 1 s (`scheduleReconnect()` im LampViewModel).
- Keepalive: Ping alle 20 s ueber die offene Session (`EspHomeLink.observe`), damit tote Verbindungen erkannt werden.
- Connect-Timeouts: 5 s API-Connect, 12 s Session-Open (Socket-Call).
- Statusunterscheidung im UI: connected / connecting / reconnecting (mit aktuellem Backoff) statt nur binär; die Android-App kennt u. a. VERIFICATION_REQUIRED und DIFFERENT_DEVICE.

### Darstellung / Aufteilung (uebernommen)

- Entities nach Funktion gruppieren, nicht als Roh-Liste: Output-Mapping NEBULA / LASER / MOTOR mit erwarteten object-ids (`rgb_light`, `star_laser`, `star_motor`; Label = Anzeigename).
- Kabel-Button als eigener Status (pressed/released) prominent anzeigen - direkt nutzbar fuer die USB-C-Button-Untersuchung in der [Emulator-Roadmap](evolve/emulator-roadmap.md).
- Command-Feedback in der UI (Erfolg/Fehler eines Service-Calls sichtbar), nicht fire-and-forget.
- Geraete-Identitaet anzeigen (Name, ESPHome-Version, MAC aus `device_info`) zur Kontrolle, dass man die richtige Lampe erwischt.

### Bewusst nicht uebernommen

- mDNS-Discovery, Szenen, Timer, Demo-Modus, Identitaets-Flow mit "Geraet vergessen" - Lamp Remote hat einen festen Host + Key aus der Config.
- FLAG_SECURE-Aequivalent (Android-Screenshot-Schutz) - im lokalen Browser nicht sinnvoll.

## Code

Die Umsetzung liegt in [`tools/lamp-remote/`](../../tools/lamp-remote/) im selben Repo: `app.py` (Flask + `aioesphomeapi`; Hintergrund-Thread pollt die ESPHome Native API mit Reconnect-Backoff und Keepalive), `start.sh`/`stop.sh`, `requirements.txt` und ein eigenes README mit Erstinstallation und Bedienung. Config ausschliesslich lokal in `config.local.yaml` (git-ignored), nichts hartcodiert; die App ist portabel und aus jedem Verzeichnis startbar.

## Abgrenzung

- Kein Ersatz fuer die Android-App (Bliss Lite) und fuer Home Assistant; reines Entwickler-/Diagnose-Werkzeug.
- Keine Aenderung an der Lampen-Firmware; die App nutzt ausschliesslich die oeffentliche ESPHome Native API.

[Evolve Uebersicht](evolve/overview.md) · [Emulator](evolve/emulator.md) · [Emulator-Roadmap](evolve/emulator-roadmap.md)
