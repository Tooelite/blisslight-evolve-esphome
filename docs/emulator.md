# Emulator-assisted firmware diagnosis

[BekenEmulator](https://github.com/openshwprojects/BekenEmulator) executes BK7231N firmware without repeated hardware flashing. This guide applies to the **BlissLights Evolve SKY-EVOLVE-B-RCWB** with a **Tuya CBU / BK7231N** module. It isolates loader, startup and firmware behavior; it does not replace validation on the physical projector.

[Setup and lifecycle](emulator-setup.md) · [Roadmap](emulator-roadmap.md) · [Upstream baseline](#public-upstream-baseline)

> [!IMPORTANT]
> Current project support covers app-only input validation, ARM startup, initialization diagnosis and process lifecycle. It does not establish an ESPHome API exchange, command-driven lamp control, bootloader/OTA behavior or physical hardware acceptance.

## Choose the correct input

Project-specific runs must execute the same application bytes as the private reference UF2 flashed to the Evolve. Verify that relationship before interpreting a run. A local rebuild, another projector's image or a synthetic API implementation can answer a different question, but none is a substitute for the reference input.

| Input | Permitted use |
| --- | --- |
| Complete encoded BK7231N app container, exactly `0x118F70` bytes | Current `start.sh` input. Internal format, application/header CRC and RBL data-hash checks must pass. |
| Private reference UF2 | Byte-for-byte source of truth for the reference application. It is not renamed and executed as a BIN. |
| Complete 2 MiB own-device image | Later, separately labeled boot-path diagnosis after lamp-function acceptance. The reconstructed image must retain that label. |
| Local rebuild, another device's image, synthetic API implementation, partial dump or assumed padding | Not a substitute for the verified reference and not valid evidence of reference behavior. |

App-only execution cannot validate the bootloader, a complete boot or OTA. Exact UF2 metadata/range validation and execution are not implemented. The [pre-OTA gate](emulator-roadmap.md#pre-ota-emulator-gate) currently authorizes no OTA transfer. Never rename a UF2 to BIN or fill unknown regions with assumed data.

Keep firmware, credentials, readbacks, logs, captures, device identifiers and local paths out of tracked files. Repo-internal images and runtime data belong only in ignored `scripts/emulator/emulator-tmp/`.

## What the current scripts do

Setup builds a pinned upstream commit with the project app-only patch. The mandatory ignored `config.yaml` selects the image, emulator, arguments, environment and limits; a strict standard-library reader parses it without PyYAML. The optional SHA-256 pin checks image identity but does not replace the loader's internal checks.

Start uses the configured image directly read-only and launches one process group under GNU `timeout` and Bubblewrap. The runtime holds one process-identity record, one log and a scratch directory. Stop validates the recorded process identity, terminates the process group and removes only the runtime, preserving the build and source images. No supervisor process is used. These are lifecycle properties, not lamp-function acceptance. The [setup guide](emulator-setup.md) gives the operating procedure and its limits.

## Verification status

The table separates observed behavior from the proof still missing. A successful entry in one row does not satisfy another row's acceptance criteria.

| Area | Demonstrated | Not yet demonstrated |
| --- | --- | --- |
| Application input | The decrypted reference app matches an independent official ltchiptool decode byte-for-byte. Application/header CRCs and the RBL data hash pass. | Exact-byte UF2 execution, full-boot/OTA validation and a composite boot-path run. |
| Own-device image | The reconstructed archive is verified offline and remains labeled as reconstructed. Private build/readback evidence is summarized in the [roadmap appendix](emulator-roadmap.md#own-device-full-dump). | Direct verified sector-0/full-range UART acquisition and physical restoration. |
| CPU/startup | The LibreTiny 1.14.0 banner and real ARM instruction execution were observed. Bounded runs completed without a fatal emulator error or reset-counter entry. | Long-duration RTOS/ESPHome stability, exact long-run instruction accounting and API behavior. |
| Lifecycle | Nine focused tests cover config, direct start/stop, limits, cleanup and failure handling. The runner uses no supervisor. | Approved input identity for diagnostic runs, `publish.sh`, real-client `status.sh` and network-resource cleanup. |
| Wi-Fi/IP | A legacy diagnostic reached association and DHCP offer/ACK under the limited conditions below. | Reproduction through current scripts, a production timer correction, sustained network stability and API reachability. |
| ESPHome API | No real client exchange has been established. | Encrypted device info, entities and state subscriptions through a real client. |
| Fog/laser/motor | GPIO/PWM initialization was observed. | Command-driven before/after virtual GPIO/PWM measurements for every channel marked `covered`; items marked `not virtualized` are documented limits, not failures ([acceptance scope](emulator-roadmap.md#lamp-function-acceptance)). |
| Button | The physical cable/power/signal path is not modeled. | A test of the actual path. A GPIO14 simulation alone is insufficient. |
| Bootloader/OTA/hardware | These areas are outside the app-only input. | Separate composite-image, exact-UF2 and physical-hardware validation. |

One hardware observation is relevant only to boot-path testing: startup was observed with the nebula and motor disconnected and the USB-C cable button non-functional. Those peripherals were not required for that startup. This is not evidence of physical actuator or button operation.

### Instruction-cap measurements

The default `EMU_MAX_INSNS: "0"` disables the upstream instruction cap for an open-ended diagnostic run; `wall_seconds` remains the outer bound. Earlier instruction-limited exits were normal upstream termination, not emulator crashes.

| Check | Measured result | Conclusion |
| --- | --- | --- |
| 10M, 50M, 100M and 200M instruction caps | Every run exited with code 0 before its 30-second wall limit. Observed runtime increased with the cap. | The configured cap was enforced. |
| 100M versus 200M | 100M took 0.84 seconds; 200M took 1.42 seconds. | The comparison confirmed the cap as the exit cause. |
| `EMU_MAX_INSNS: "0"` | The app remained alive at 0, 5 and 15 seconds under `wall_seconds: 300`. No finish/error markers appeared, and stop removed the process group and runtime. | The open-ended smoke passed. It is not a long-duration or API test. |

The final dependency-free runner smoke used system Python without PyYAML. The configured argument vector and environment matched the launched process, and the source SHA-256 remained unchanged. The run was unpinned and emitted the expected warning; it does not prove approved input identity.

### Wi-Fi result and its limits

The legacy Wi-Fi diagnostic used an explicit timer-v2 assumption and no forced MAC write. Under those conditions, the unchanged application completed PSK derivation, association and DHCP offer/ACK in the legacy virtual-peer model.

Current `start.sh` uses `--unshare-net` and does not supply those legacy peer options, so it has not reproduced the result. The observation does not establish real radio or Wi-Fi CCMP behavior, a production timer fix, sustained stability or a working ESPHome API.

## Public upstream baseline

The public upstream baseline is buildable and testable. Use this optional sequence only to compare the unmodified upstream project:

```sh
git clone https://github.com/openshwprojects/BekenEmulator.git
cd BekenEmulator
make -j2 cli tests
./unittests
```

This does not apply the project patch, create `scripts/emulator/config.yaml` or load the Evolve ESPHome app. It tests only the checked-out public baseline. Use [setup.sh](emulator-setup.md#install-the-emulator) for the pinned and patched project installation. The project patch is published under `scripts/emulator/patches/`.

## Rules for interpreting results

- **Limits.** Keep wall time bounded and isolate project-specific runs from external networks. Use positive `EMU_MAX_INSNS` values only for diagnostic caps; `"0"` disables the cap, not the wall limit.
- **Validation.** Keep application/header CRC validation strict and treat unvalidated padding separately.
- **Logging.** The supplied configuration disables ESPHome logging. Missing ESPHome log lines alone do not indicate a failure.
- **Defects.** Distinguish an emulator limitation from a firmware defect.
- **Firmware changes.** Do not change pins or pull-up/pull-down settings from emulator results alone. Emulator results alone do not approve firmware, YAML or GPIO changes.
- **Acceptance.** A log line, live PID, boot banner, DHCP lease or GPIO initialization alone is not lamp-function acceptance. Apply the [covered/not-virtualized scope](emulator-roadmap.md#lamp-function-acceptance); separate hardware acceptance uses its own explicitly authorized criteria.

## Next diagnostic step

First establish the required virtual Wi-Fi peer in phase 1. Then use an explicitly approved host-only path to TCP port `6053` and query a real `aioesphomeapi` client for device info, entities and state updates. Covered GPIO/PWM measurements follow.

Host and LAN modes that share the host network namespace reduce isolation and require explicit approval. LAN publication, manual Android connection, mDNS discovery, composite-boot and OTA checks are separate phases in the [roadmap](emulator-roadmap.md). No LAN or router action is authorized by this document.

## Cable-button boundary

The physical button is reported to be in the original USB power cable. Its electrical and signaling path has not been measured. GPIO14 is an unverified firmware hypothesis; a simulated transition does not test the physical cable. See [USB-C power-cable button](wiring.md#usb-c-power-cable-button-important).
