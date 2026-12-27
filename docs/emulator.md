# Emulator-assisted firmware diagnosis

Use [BekenEmulator](https://github.com/openshwprojects/BekenEmulator) to investigate the Evolve's BK7231N firmware without repeatedly flashing the physical projector. It is a diagnostic aid, not a substitute for hardware validation.

**Support level:** the public upstream baseline is buildable and testable. Project-specific Evolve support is limited to app-only startup and initialization diagnosis; no turnkey ESPHome control-development setup is published.

## Public baseline

Build the upstream emulator and run its module tests with:

```sh
git clone https://github.com/openshwprojects/BekenEmulator.git
cd BekenEmulator
make -j2 cli tests
./unittests
```

These commands test the public emulator baseline of the checkout being tested. They do not load or validate the Evolve ESPHome application. The experimental project-specific app-only loader and its private input are not published here.

## Evolve diagnostic coverage

| Area | What is established | What is still required |
| --- | --- | --- |
| Application input | An app-only container was validated; the decrypted application matches an independent official [`ltchiptool`](https://github.com/libretiny-eu/ltchiptool) decode byte for byte. Application/header CRCs and the RBL data hash pass. | A complete verified flash image for full-boot and OTA tests |
| CPU/startup | The LibreTiny 1.14.0 application executes real ARM instructions and emits its startup banner. A bounded run completed without a fatal emulator error or reset-counter entry. | Sustained RTOS/ESPHome stability; this is not a long-term test |
| Wi-Fi/IP | MAC-model initialization was observed. | A virtual peer, association, and IP connectivity |
| ESPHome API | The API was not reached. | Encrypted device info, entities, and state subscriptions |
| Fog/laser/motor | GPIO/PWM initialization was observed. | Command-driven before/after GPIO/PWM measurements |
| Button | The physical cable/power/signal path is not modeled. | A test of the actual path; a GPIO14 simulation is insufficient |
| Bootloader/OTA/hardware | These are outside the app-only run. | Separate boot-path and physical-hardware validation |

The established results support startup and initialization diagnosis only. They do not justify approving firmware, YAML, or GPIO changes.

## Current initialization blocker

During initialization, the reference application executes a 32-bit write of `0x00000009` to address `0x01050000`. A build-map cross-reference places the surrounding code in system-control initialization, but does not identify the register semantics or required reset state. The emulator maps the previously unmapped page and continues; subsequent execution is **not** evidence that initialization succeeded.

The next diagnostic step is to identify the address/register and its required boot/reset state against BDK 3.0.78, add a focused public test, and rerun the unchanged reference application. Until then, neither a missing peripheral model nor a firmware defect may be assumed.

## Rules for diagnostic runs

- Bound instruction count and wall time, and keep project-specific runs network-isolated.
- An app-only container is not a complete 2 MiB flash dump. Never rename a UF2 to BIN or fill unknown regions with assumed data.
- Keep application/header CRC validation strict and treat unvalidated padding separately.
- Missing ESPHome log lines are not a failure indicator because the supplied configuration disables ESPHome logging.
- Treat an emulator limitation separately from a firmware defect. An unmapped memory access is an unresolved diagnostic result, not a successful initialization.
- Do not change pins or pull-up/pull-down settings solely because an emulator test appears to work. Confirm proposed changes with the [operational checks](troubleshooting.md) on the physical Evolve.

## Button-specific limit

The physical button is reported to be in the **original USB power cable**. Its electrical and signaling path has not been measured. GPIO14 is only an unverified firmware hypothesis; a simulated GPIO14 transition does not test the physical cable button. See [USB-C power-cable button](wiring.md#usb-c-power-cable-button-important).

For firmware work, use the [build guide](build.md) and [flashing guide](flash.md). Private firmware, credentials, readbacks, logs, device identifiers, and local paths must remain outside this repository.
