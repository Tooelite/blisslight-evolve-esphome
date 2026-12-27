# Emulator

Status: feasibility review, 27 December 2026. This is a status note, not a working emulator setup for the project firmware.

- Upstream: [`openshwprojects/BekenEmulator`](https://github.com/openshwprojects/BekenEmulator), commit `8b462686bb638d8a378c8f2f32b746cea8af7787` from 24 December 2026, GPL-3.0.
- The upstream build with `make -j2 cli tests` completed successfully.
- Upstream tests: 60,869 checks in 74 suites without failures.
- A public BK7231N test with LibreTiny 1.0.2 completed with 2/2 passing cases. This is not evidence for LibreTiny 1.14.0 or the project-specific ESPHome firmware.
- The project-specific reference has not yet been started in the emulator: the current BK7231N loader offers no suitable app-only entry point, and no complete verified flash dump is available.
- No conclusions about real GPIO/button behavior, Wi-Fi/API, bootloader/OTA, or electrical hardware can be drawn from these results.
- Button investigations must account for the user-reported physical button in the original USB power cable. A simulated GPIO14 transition alone does not test that cable button; see [USB-C power-cable button](wiring.md#usb-c-power-cable-button-important).
- Possible next step: a separate app-only loader pilot, initially with public synthetic fixtures.

BekenEmulator is treated as an external, commit-pinned dependency. Private firmware, private YAML configurations, credentials, readbacks, logs, IP/MAC addresses, device IDs, and private paths remain outside this repository.
