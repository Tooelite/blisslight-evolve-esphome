# Changelog

## v0.3-dev - 2026-11-16

- Current CBU/BK7231N configuration using official ESPHome-dev commit `602cbff184c105be128a01f8d61994407988a914`, with upstream LibreTiny 1.14.0 / Beken BDK 3.0.78 defaults.
- **Fixed Evolve Wi-Fi connection timeouts:** use `wifi.hidden: true` for a direct SSID connection without initial scan-based BSSID/channel selection. The reference firmware connected to Wi-Fi and answered an encrypted API device-info request on 2026-11-16. Retain the original hardware MAC and GPIO assignments; logger shutdown is not a demonstrated Wi-Fi fix. [Evidence and limits](docs/evolve/troubleshooting.md#confirmed-evolve-wi-fi-fix-wifihidden-true)
- Disable ESPHome logging with `level: NONE`, `boot_log_level: NONE` and `baud_rate: 0`.
- Add instructions for a private YAML and for building, checking and flashing the firmware. [Build guide](docs/evolve/build.md) · [Flash guide](docs/evolve/flash.md)

## v0.3-dev - 2026-12-27

- **Restored the cable-button pin mode to the external working reference:** GPIO14 is again configured as `INPUT_PULLDOWN_16` with `inverted: false` (line idles LOW, reads HIGH while pressed), as in the initial configuration of 2026-11-16. An undocumented edit on 2026-12-27 had changed it to `INPUT_PULLUP`/`inverted: true`, contradicting the reference evidence; it never ran on the projector and does not explain its non-functional cable button. Not hardware-validated on this device. [Cable-button evidence base](docs/evolve/emulator-roadmap.md#cable-button-evidence-base)
