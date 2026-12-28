# Emulator-assisted firmware diagnosis

Use [BekenEmulator](https://github.com/openshwprojects/BekenEmulator) to investigate the Evolve's BK7231N firmware without repeatedly flashing the physical projector. It is a diagnostic aid, not a substitute for hardware validation.

**Support level:** the public upstream baseline is buildable and testable. Project-specific support is limited to app-only startup, initialization diagnosis, and scripted process lifecycle. A historical bounded diagnostic run predating the current scripts also reached association and DHCP offer/ACK in a legacy virtual-peer model under an explicit timer-v2 assumption and without a forced MAC write. No real ESPHome API client exchange or command-driven control is established. The pinned build and bounded start/stop interface are documented in [Reproducible BK7231N emulator setup and lifecycle](emulator-setup.md).

## Reference firmware identity

Project-specific runs must execute the **same application bytes as the private reference UF2 flashed to the Evolve**. Verify the application byte-for-byte before execution. A local rebuild, another projector image, or a synthetic API implementation is not a substitute.

The current input is app-only. It is not a complete 2 MiB flash dump and cannot validate the bootloader, full boot, or OTA path. The current start scripts reject a 2 MiB full backup as `app_image`; the reconstructed own-device image is reserved for the later, separately labeled boot-path diagnosis after lamp-function acceptance. UF2 metadata/range validation and an exact-byte UF2 pre-OTA gate are not implemented; the roadmap currently authorizes no emulator-based OTA transfer. Never rename a UF2 to BIN or fill unknown regions with assumed data.

## Project installation

Install the pinned and patched emulator and create the ignored local YAML configuration with:

```bash
scripts/emulator/setup.sh
# Edit scripts/emulator/config.yaml and set app_image before start.sh.
```

Setup builds under `scripts/emulator/emulator-tmp/` and writes `scripts/emulator/config.yaml` with the image and emulator paths, the emulator arguments and environment, the optional `expect_sha256` pin, and the lifecycle limits. On a blank system the provisioned `app_image` is `null`; start refuses it until the user configures a valid file. Start requires the config and uses its exact image path directly read-only, without copying or searching for an image. A repo-internal source must stay inside ignored `emulator-tmp/`. Start and stop accept no arguments and read all public settings from that file:

```bash
scripts/emulator/start.sh
scripts/emulator/stop.sh
```

Start reads the mandatory local configuration, records the source hash at start, and binds the configured source directly read-only. Logs and control state stay in `emulator-tmp/runtime/`; no image copy is created there. Stop removes only the runtime and preserves the build and source images. See [Installation and configuration](emulator-setup.md) for config keys, permissions, rebuilds, and evidence limits.

## Public upstream baseline

For comparison without the project configuration, build the unmodified upstream emulator and run its module tests with:

```sh
git clone https://github.com/openshwprojects/BekenEmulator.git
cd BekenEmulator
make -j2 cli tests
./unittests
```

This manual sequence is not the project installation: it neither applies the project patch nor creates `scripts/emulator/config.yaml`. It tests only the public baseline of the checkout being tested and does not load or validate the Evolve ESPHome application. The project patch is published under `scripts/emulator/patches/`. Private values must stay out of tracked files; any repo-internal image, log, or runtime state is confined to ignored `scripts/emulator/emulator-tmp/`.

## Evidence matrix

| Area | Established | Not established |
| --- | --- | --- |
| Application input | The decrypted application matches an independent official [`ltchiptool`](https://github.com/libretiny-eu/ltchiptool) decode byte for byte. Application/header CRCs and the RBL data hash pass. The reconstructed own-device archive is verified offline and must remain labeled as reconstructed. | Full-boot and OTA validation with that reconstructed image; a direct verified sector-0/full-range UART read; physical restoration |
| CPU/startup | The LibreTiny 1.14.0 application executes real ARM instructions. Bounded runs completed without a fatal emulator error or reset-counter entry. Diagnostic runs with 10M, 50M, 100M, and 200M instruction caps exited with code 0 before their 30-second wall limit; observed runtime increased with the cap, supporting enforcement of the configured limit. A comparison run measured 1.42 seconds at 200M and 0.84 seconds at 100M, confirming the cap as the exit cause. With `emulator_env.EMU_MAX_INSNS` set to `"0"`, the same portable app image then remained alive through 5- and 15-second checks with `exit_code: null` and no finish markers, and was left running under `wall_seconds: 300`. After the config-driven refactor, a new real run passed 0-, 5-, and 15-second checks with the configured command and environment, an unchanged source hash, and clean stop cleanup. The YAML-migrated local config passed the same real-run and cleanup checks. | Long-duration RTOS/ESPHome stability and exact long-run instruction accounting; the 15-second check is not a long-term or API test |
| Script lifecycle | An earlier unpinned real-app diagnostic start emitted the warning, verified loader markers, reached the LibreTiny banner with live isolated process groups, and used the then-current external runtime copy. Stop removed the process groups and runtime; repeated stop was idempotent. After the portable refactor, the public lifecycle tests pass with synthetic inputs and fake emulators, covering the portable runtime path, config-only limits, direct read-only source use without an image copy, read-only control state, fail-closed records, concurrency, active-run setup refusal, rollback, and verified removal of only `emulator-tmp/runtime/`. | Approved identity from unpinned starts; long-duration stability and API-based status. This is not lamp-function acceptance |
| Wi-Fi/IP | Historical experiment predating the current scripts: under an explicit timer-v2 diagnostic assumption and without a forced MAC write, the unchanged application completed PSK derivation, association, and DHCP offer/ACK in the legacy virtual-peer model. | Reproduction through the current `start.sh`, a production timer correction, real radio/CCMP behavior, sustained network stability, and API reachability |
| ESPHome API | No real client exchange has been established. | Encrypted device info, entities, and state subscriptions through an established client |
| Fog/laser/motor | GPIO/PWM initialization was observed. | Command-driven before/after virtual GPIO/PWM measurements for channels marked `covered` in the frozen acceptance matrix; items marked `not virtualized` are documented limits, not failures ([acceptance scope](emulator-roadmap.md#lamp-function-acceptance)) |
| Button | The physical cable/power/signal path is not modeled. | A test of the actual path; a GPIO14 simulation is insufficient |
| Bootloader/OTA/hardware | These are outside the app-only run. | Separate boot-path and physical-hardware validation |

The Wi-Fi result is historical diagnostic evidence only. Current `start.sh` uses `--unshare-net` and does not supply the legacy virtual-peer options; no reproduction through it is established. The experiment is not proof of real radio behavior, Wi-Fi CCMP, a production emulator fix, or a working ESPHome API. The established results do not justify approving firmware, YAML, or GPIO changes.

## Next measurable proof goal

Establish a real encrypted ESPHome API exchange with `aioesphomeapi`, then receive device info, entities, and state updates. The implementation plan provides the verified endpoint first through an explicitly approved host-only path and afterwards through an explicitly approved LAN address and port of the host. Manual Android configuration and `_esphomelib._tcp.` mDNS discovery are separate acceptance checks. No LAN or router action is authorized by this document. The acceptance criteria and order are maintained in the [emulator roadmap](emulator-roadmap.md).

## Rules for diagnostic runs

- Bound wall time and isolate project-specific runs from external networks. Use a positive `EMU_MAX_INSNS` value in `emulator_env` only for diagnostic instruction caps; `"0"` disables that cap while the wall limit remains active.
- Keep application/header CRC validation strict and treat unvalidated padding separately.
- Missing ESPHome log lines are not a failure indicator because the supplied configuration disables ESPHome logging.
- Treat an emulator limitation separately from a firmware defect.
- Do not change pins or pull-up/pull-down settings solely because an emulator test appears to work. Require separate physical validation.
- Keep private firmware, credentials, readbacks, logs, captures, device identifiers, and local paths out of tracked files. User-provided repo-internal images and disposable emulator logs/runtime state inside this checkout must remain inside ignored `scripts/emulator/emulator-tmp/`.

## Button-specific limit

The physical button is reported to be in the **original USB power cable**. Its electrical and signaling path has not been measured. GPIO14 is only an unverified firmware hypothesis; a simulated GPIO14 transition does not test the physical cable button. See [USB-C power-cable button](wiring.md#usb-c-power-cable-button-important).
