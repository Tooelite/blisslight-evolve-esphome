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
[![Platform: LibreTiny](images/badge-platform-libretiny.svg)](docs/build.md#reference-toolchain)
[![Hardware: Tuya CBU / BK7231N](images/badge-hardware-bk7231n.svg)](docs/devices/evolve.md)
[![Guide: OTA](images/badge-guide-ota.svg)](docs/ota.md)

## Projectors

| Model | Hardware | What is available |
| --- | --- | --- |
| [BlissLights Sky Lite Evolve](docs/devices/evolve.md) | `SKY-EVOLVE-B-RCWB`, Tuya CBU / BK7231N | Firmware configuration, installation and recovery guides |
| [Nigecue SK20](docs/devices/sk20.md) | `ST60_Control_Board_V2.4`, Tuya CB3S / BK7231N | Hardware identification |

<img src="images/star-projectors-banner.jpg" alt="BlissLights Sky Lite Evolve and Nigecue SK20 projecting a starfield" width="680">

## Get started

The steps below are for the **BlissLights Sky Lite Evolve**. The firmware lets you control the RGBW nebula, laser and rotation over your local network using Home Assistant.

**Confirmed Evolve Wi-Fi fix:** Keep `wifi.hidden: true` in the supplied YAML. It selects the direct SSID connection path that worked on the tested projector; the router can keep broadcasting its SSID. [Fix and verification](docs/troubleshooting.md#confirmed-evolve-wi-fi-fix-wifihidden-true)

**Android app in development.** I’m building a companion app for anyone who wants to control the projector directly over their local network without setting up Home Assistant.

1. <img src="images/esphome-logomark.svg" width="24" height="24" alt="ESPHome">&nbsp;&nbsp; **Build the firmware.** Follow the guide to prepare your private configuration and build the firmware. [Build guide](docs/build.md)
2. <img src="images/ltchiptool-icon.png" width="24" height="24" alt="">&nbsp;&nbsp; **Install and verify with ltchiptool.** Read the flashing and safety instructions before opening the projector. [Flashing guide](docs/flash.md)
3. <img src="images/home-assistant-logo.svg" width="24" height="24" alt="">&nbsp;&nbsp; **Connect to Home Assistant.** Add the projector through the ESPHome integration. Start here if ESPHome is already installed. [Connection guide](docs/connect.md)

Already running ESPHome? See how to build, upload and verify an update over Wi-Fi. [OTA update guide](docs/ota.md)

## Hardware

| Function | CBU / BK7231N | Validation status |
| --- | --- | --- |
| RGBW | GPIO6, GPIO26, GPIO24, GPIO9 | Previously documented; not revalidated in the emulator |
| Laser | GPIO8 | Previously documented; not revalidated in the emulator |
| Motor | GPIO7 | Previously documented; not revalidated in the emulator |
| Button | GPIO14 | Unverified hypothesis; physical button is in the original USB power cable |
| Status LED | GPIO15 | Local template edit; not hardware-validated |
| UART1 RX / TX | GPIO10 / GPIO11 | Documented UART assignment |

The template configures the button input as `INPUT_PULLDOWN_16` with `inverted: false`, matching the working reference configuration for this model and the initial repository configuration of 2026-11-16. A brief edit on 2026-12-27 (`INPUT_PULLUP`, `inverted: true`) contradicted the reference evidence, was reverted the same evening, and never ran on the projector. This setting and the GPIO15 status-LED edit remain **not hardware-validated** and do not prove the cable button's electrical interface. See [USB-C power-cable button](docs/wiring.md#usb-c-power-cable-button-important) and [firmware pin assignments](docs/wiring.md#firmware-pin-assignments).

Use the original projector power supply. Keep the laser electrically disconnected while the device is open. An ESPHome UF2 is an application image, not a complete raw flash dump.

## Development

- [Emulator-assisted firmware diagnosis](docs/emulator.md) — verified scope and evidence limits.
- [Reproducible emulator setup and lifecycle](docs/emulator-setup.md) — pinned build plus bounded, isolated start/stop scripts.
- [Emulator roadmap](docs/emulator-roadmap.md) — next measurable proof steps and acceptance criteria.
- [USB-C power-cable button](docs/wiring.md#usb-c-power-cable-button-important) — physical location, unverified GPIO14 mapping and implications for firmware and emulator tests.

## License

The [MIT License](LICENSE) applies to Tooelite's original contributions to the ESPHome configuration and documentation in this repository.

Third-party material retains its own terms. This includes the configuration contributed by Dawk323, the original firmware archive in `firmware/recovery/`, the ESPHome logos and other third-party images.

## Credits

[Dawk323](https://www.elektroda.com/rtvforum/topic3984240.html) provided the ESPHome configuration and original firmware reference. [helge1](https://www.elektroda.com/rtvforum/topic3984240.html#21136263) contributed configuration feedback.

The BlissLights and Sky Lite Evolve names identify the hardware covered by this independent project. Rights to the BlissLights branding and original manufacturer firmware remain with their respective holders.

The ESPHome and Home Assistant logos are trademarks of the Open Home Foundation. [Official brand assets](https://github.com/OpenHomeFoundation/brand-assets)

The ltchiptool icon comes from Kuba Szczodrzyński’s ltchiptool project. [Original icon](https://github.com/libretiny-eu/ltchiptool/blob/f3d3af8dd963008f22a31017be84239b4020c19b/ltchiptool/gui/ltchiptool.ico) · [ltchiptool license](images/ltchiptool-LICENSE.txt)
