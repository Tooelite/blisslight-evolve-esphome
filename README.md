# ESPHome for star projectors

<a href="https://esphome.io/">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="images/esphome-logo-on-dark.svg">
    <img src="images/esphome-logo-on-light.svg" alt="ESPHome" width="160">
  </picture>
</a>

An independent ESPHome firmware project for local control of star projectors.

[![Project license: MIT](images/badge-license-mit.svg)](LICENSE)
[![Firmware: ESPHome](images/badge-firmware-esphome.svg)](https://esphome.io/)
[![Platform: LibreTiny](images/badge-platform-libretiny.svg)](docs/evolve/build.md#reference-toolchain)
[![Hardware: Tuya CBU / BK7231N](images/badge-hardware-bk7231n.svg)](docs/evolve/overview.md)
[![Guide: OTA](images/badge-guide-ota.svg)](docs/evolve/ota.md)

## Projectors

| Model | Hardware | What is available |
| --- | --- | --- |
| [BlissLights Sky Lite Evolve](docs/evolve/overview.md) | `SKY-EVOLVE-B-RCWB`, Tuya CBU / BK7231N | Firmware configuration, installation, recovery and emulator-based diagnostic guides |
| [Nigecue SK20](docs/sk20/overview.md) | `ST60_Control_Board_V2.4`, Tuya CB3S / BK7231N | Hardware identification |

<img src="images/star-projectors-banner.jpg" alt="BlissLights Sky Lite Evolve and Nigecue SK20 projecting a starfield" width="680">

## Zuletzt bestätigte Firmware für den BlissLights Evolve

Die zuletzt nachweislich funktionierende Firmware ist **v0.3-dev** vom **16.11.2026**.

| Komponente | Version |
|---|---|
| YAML | `galaxy-evolve-v0.3-dev.yaml` |
| ESPHome | `2026.12.0-dev` |
| ESPHome-Commit | `602cbff184c105be128a01f8d61994407988a914` |
| LibreTiny | `1.14.0` |
| Beken BDK | `3.0.78` |
| Image | `firmware.uf2` |

**Entscheidend für die WLAN-Funktion war `wifi.hidden: true`.**

Am realen Projektor wurden der erfolgreiche Flash mit Datenverifikation, die WLAN-Verbindung und die verschlüsselte ESPHome-API bestätigt. Eine vollständige Funktionsabnahme aller Hardwarekomponenten steht noch aus.

[Nachweis im Firmware-Repository](docs/evolve/troubleshooting.md#confirmed-evolve-wi-fi-fix-wifihidden-true)

## Recovery-Roadmap für den Evolve

**Status OFFEN · 29.12.2026** — Keine Projektion, keine Anzeige am Kabeltaster, keine Anmeldung an der FRITZ!Box und kein sichtbares Ersatz-WLAN `Galaxy-Evolve`. Ein Softbrick ist möglich. Der Zusammenhang mit einem Update und die aktuell installierte Version sind ungeklärt.

- [ ] **Versorgung und Reset prüfen.** Vor dem Öffnen und Umstecken die Stromversorgung trennen. Den [Laser elektrisch abstecken](docs/evolve/flash.md#disconnect-the-laser), bevor das geöffnete Gerät eingeschaltet wird. Originalnetzteil verwenden, keine Versorgung vom FT232 einspeisen. Am CBU 3V3 und CEN gegen GND beim Einschalten prüfen. Bei instabiler Versorgung oder dauerhaft niedrigem CEN zuerst den Versorgungs- bzw. Resetpfad untersuchen.
- [ ] **Bootloader über UART1 abfragen.** Mit dem [FT232 und ltchiptool](docs/evolve/wiring.md#chip-identification-requires-download-mode) Chipkennung und Flashgröße ohne Schreibzugriff ermitteln. Bei ausbleibender Antwort Port, 3,3-V-Logikpegel, Masse, TX/RX und CEN prüfen. Fehlende UART2-Ausgaben sind bei deaktiviertem Logger kein Beleg für einen Defekt.
- [ ] **Fehlerzustand vor jedem Schreibversuch sichern.** Den [gesamten Flash](docs/evolve/flash.md#back-up-the-complete-flash) auslesen, 2.097.152 Byte und SHA-256 prüfen und den Dump privat aufbewahren. Bei [CRC-Fehler an Adresse null](docs/evolve/flash.md#crc-failure-at-address-zero) die Teilsicherung kennzeichnen und vor dem Schreiben anhalten.
- [ ] **Anwendung vergleichen und Wiederherstellung entscheiden.** Den App-Bereich mit den entsprechenden Nutzdaten der privaten Referenz-UF2 von v0.3-dev vergleichen. Falls eine Wiederherstellung der Anwendung nötig ist, das passende [Evolve-UF2 prüfen und mit Verifikation flashen](docs/evolve/flash.md#check-the-exact-image).
- [ ] **Optionaler Rückweg über die Originalfirmware.** Falls die direkte ESPHome-Recovery scheitert, nach vollständiger Sicherung das geprüfte Original-Backup des eigenen Geräts bevorzugen. Das [Referenzarchiv](firmware/recovery/README.md) stammt von einem anderen Evolve. Vor seiner Verwendung die Hardwarekompatibilität klären. Ein [vollständiger Restore](docs/evolve/recovery.md) überschreibt den Bootloader und gerätespezifische Daten einschließlich möglicher Kalibrierwerte.
  - Originalfirmware schreiben und vor dem ersten Start durch vollständiges Rücklesen mit dem Originalimage vergleichen. Nach einem Kaltstart die lokale Funktion anhand von Taster und RGBW prüfen. Eine Cloud-Anmeldung ist dafür nicht erforderlich.
  - Erst bei erfolgreichem Vergleich und bestätigtem Start [ESPHome v0.3-dev als UF2 über UART1 installieren](docs/evolve/flash.md#flash-sequence). Keine Rohimage-Offsets auf die UF2 anwenden. Bei Fehlern anhalten und den Befund sichern.
- [ ] **Wiederanlauf bestätigen.** Nach einem Kaltstart die aktuelle WLAN-Anmeldung und die Firmwareversion über die verschlüsselte ESPHome-API prüfen. Taster und Projektion bei geschlossenem Gerät testen. Messergebnisse und verbleibende Fehler dokumentieren, bevor der Vorgang geschlossen wird.

## Get started

The steps below are for the **BlissLights Sky Lite Evolve**. The firmware lets you control the RGBW nebula, laser and rotation over your local network using Home Assistant.

**Confirmed Evolve Wi-Fi fix:** Keep `wifi.hidden: true` in the supplied YAML. It selects the direct SSID connection path that worked on the tested projector; the router can keep broadcasting its SSID. [Fix and verification](docs/evolve/troubleshooting.md#confirmed-evolve-wi-fi-fix-wifihidden-true)

**Android app in development.** I’m building a companion app for anyone who wants to control the projector directly over their local network without setting up Home Assistant.

1. <img src="images/esphome-logomark.svg" width="24" height="24" alt="ESPHome">&nbsp;&nbsp; **Build the firmware.** Follow the guide to prepare your private configuration and build the firmware. [Build guide](docs/evolve/build.md)
2. <img src="images/ltchiptool-icon.png" width="24" height="24" alt="">&nbsp;&nbsp; **Install and verify with ltchiptool.** Read the flashing and safety instructions before opening the projector. [Flashing guide](docs/evolve/flash.md)
3. <img src="images/home-assistant-logo.svg" width="24" height="24" alt="">&nbsp;&nbsp; **Connect to Home Assistant.** Add the projector through the ESPHome integration. Start here if ESPHome is already installed. [Connection guide](docs/evolve/connect.md)

Already running ESPHome? See how to build, upload and verify an update over Wi-Fi. [OTA update guide](docs/evolve/ota.md)

## Hardware

[Hardware-Rekonstruktion REV1.6 und USB-C-Taster](docs/evolve/hardware.md) · [KiCad-Teilplan](hardware/evolve/evolve.kicad_sch) · **Offen** — Versorgung, KEY und LED am Gerät messen.

| Function | CBU / BK7231N | Validation status |
| --- | --- | --- |
| RGBW | GPIO6, GPIO26, GPIO24, GPIO9 | Previously documented; not revalidated in the emulator |
| Laser | GPIO8 | Previously documented; not revalidated in the emulator |
| Motor | GPIO7 | Previously documented; not revalidated in the emulator |
| Button | GPIO14 | Unverified hypothesis; physical button is in the original USB power cable |
| Status LED | GPIO15 | Local template edit; not hardware-validated |
| UART1 RX / TX | GPIO10 / GPIO11 | Documented UART assignment |

The template configures GPIO14 as `INPUT_PULLDOWN_16` with `inverted: false`. The physical signal path from the [USB-C cable button](docs/evolve/wiring.md#usb-c-power-cable-button-important) and the [GPIO15 LED assignment](docs/evolve/wiring.md#firmware-pin-assignments) still need hardware verification.

Use the original projector power supply. Keep the laser electrically disconnected while the device is open. An ESPHome UF2 is an application image, not a complete raw flash dump.

[Back up your projector](docs/evolve/flash.md#uart-backup-procedures) · [Diagnose a read failure](docs/evolve/troubleshooting.md#flash-read-fails-at-address-zero) · [Restore the community firmware](docs/evolve/recovery.md)

## Development

- [Evolve bootloader checks](docs/evolve/bootloader-reconstruction.md) - verify a local image and understand the limits of a reconstructed backup.
- [Emulator-assisted firmware diagnosis](docs/evolve/emulator.md) - verified scope and evidence limits.
- [Reproducible emulator setup and lifecycle](docs/evolve/emulator-setup.md) - pinned build plus bounded, isolated start/stop scripts.
- [Emulator roadmap](docs/evolve/emulator-roadmap.md) - next measurable proof steps and acceptance criteria.
- [Lamp Remote (concept)](docs/lamp-remote/README.md) - local helper app that polls the lamp over the encrypted native API and shows entities live in the browser, with remote control.
- [USB-C power-cable button](docs/evolve/wiring.md#usb-c-power-cable-button-important) - physical location, unverified GPIO14 mapping and implications for firmware and emulator tests.

## License

The [MIT License](LICENSE) applies to Tooelite's original contributions to the ESPHome configuration and documentation in this repository.

Third-party material retains its own terms. This includes the configuration contributed by Dawk323, the original firmware archive in `firmware/recovery/`, the ESPHome logos and other third-party images.

## Credits

[Dawk323](https://www.elektroda.com/rtvforum/topic3984240.html) provided the ESPHome configuration and original firmware reference. [helge1](https://www.elektroda.com/rtvforum/topic3984240.html#21136263) contributed configuration feedback.

The BlissLights and Sky Lite Evolve names identify the hardware covered by this independent project. Rights to the BlissLights branding and original manufacturer firmware remain with their respective holders.

The ESPHome and Home Assistant logos are trademarks of the Open Home Foundation. [Official brand assets](https://github.com/OpenHomeFoundation/brand-assets)

The ltchiptool icon comes from Kuba Szczodrzyński’s ltchiptool project. [Original icon](https://github.com/libretiny-eu/ltchiptool/blob/f3d3af8dd963008f22a31017be84239b4020c19b/ltchiptool/gui/ltchiptool.ico) · [ltchiptool license](images/ltchiptool-LICENSE.txt)
