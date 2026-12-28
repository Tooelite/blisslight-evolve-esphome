# Lamp Remote (Konzept)

Hilfsapp fuer den Debian-Laptop: pollt die Lampe staendig ueber die verschluesselte ESPHome Native API (TCP 6053, 32-Byte-Key) und zeigt Entities nahezu in Echtzeit im Browser an (localhost). Zusaetzlich Fernbedienung: Licht/Laser/Motor/Switches schalten, Helligkeit und Motor-Speed stellen.

## Warum

- Schnelles Lagebild der Lampe ohne Home Assistant und ohne die Android-App (z. B. fuer Diagnose, Entwicklung, USB-C-Button-Untersuchung).
- Direkte Service-Calls zum Testen von Entities waehrend der Firmware-Entwicklung (z. B. Button-Reaktion live verfolgen).

## Architektur (Skizze)

- Python 3 auf dem Debian-Laptop, Pakete: `aioesphomeapi`, `flask`.
- Hintergrund-Thread: `APIClient(host, port, noise_psk=api_key)`, `connect()`, `device_info()`, `list_entities()`, `subscribe_states()`; Reconnect mit Backoff.
- Webserver auf `127.0.0.1` nur lokal: `GET /api/state` (Snapshot aller Entities, UI pollt alle 500 ms), `POST /api/command` (ESPHome-Service-Call, z. B. `light.turn_on` mit `brightness`, `fan.set_speed`).
- Config `config.local.ini` neben der App (git-ignored, nie im Repo): `host`, `port`, `api_key` (base64, 32 Bytes; wird beim Start validiert).

## Sicherheit

- API-Key liegt ausschliesslich in der lokalen, git-ignored Config-Datei; wird nie geloggt.
- Web-UI bindet nur an `127.0.0.1`; kein Zugriff aus dem Netz.
- Keine Credentials in Logs oder im Repo.

## Offene Punkte / Ausblick

- Mehrere Lampen (Evolve + spaeter SK20) ueber ein Config-Profil waehlbar.
- Entitaeten gruppieren/benennen je Modell (Evolve: Star Light/Star Laser/Star Motor; SK20: SK20 Light/Laser/Motor).
- Button-Events live loggen (hilfreich fuer die USB-C-Button-Untersuchung in der [Emulator-Roadmap](evolve/emulator-roadmap.md)).
- Optional: read-only Modus (nur Anzeige, keine Service-Calls).

## Abgrenzung

- Kein Ersatz fuer die Android-App (Bliss Lite) und fuer Home Assistant; reines Entwickler-/Diagnose-Werkzeug.
- Keine Aenderung an der Lampen-Firmware; die App nutzt ausschliesslich die oeffentliche ESPHome Native API.

[Evolve Uebersicht](evolve/overview.md) · [Emulator](evolve/emulator.md) · [Emulator-Roadmap](evolve/emulator-roadmap.md)
