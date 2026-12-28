# Emulator-assisted firmware diagnosis

Use [BekenEmulator](https://github.com/openshwprojects/BekenEmulator) to inspect the BK7231N application used by the **BlissLights Evolve SKY-EVOLVE-B-RCWB** with a **Tuya CBU / BK7231N** module. Emulator results supplement, but do not replace, validation on the physical projector.

[Setup and lifecycle](emulator-setup.md) · [Roadmap](emulator-roadmap.md) · [Upstream baseline](#public-upstream-baseline)

> [!IMPORTANT]
> App-only runs do not establish an ESPHome API exchange, command-driven lamp control, bootloader/OTA behavior, radio performance or physical hardware acceptance.

## Choose the correct input

Project-specific runs must use the same application bytes as the private reference UF2 flashed to the Evolve. Verify that byte relationship before interpreting a run.

| Input | Permitted use |
| --- | --- |
| Complete encoded BK7231N app container, exactly `0x118F70` bytes | Current `start.sh` input. The loader checks the container format, application/header CRCs and RBL data hash. |
| Private reference UF2 | Byte-for-byte source of truth for the reference application. Do not rename it and execute it as a BIN. |
| Complete 2 MiB own-device image | Later, separately labeled boot-path diagnosis after lamp-function acceptance. Keep the reconstructed label. |
| Local rebuild, another device's image, synthetic API implementation, partial dump or assumed padding | Not a substitute for the verified reference and not evidence of reference behavior. |

App-only execution cannot validate the bootloader, a complete boot or OTA. Exact UF2 metadata/range validation and execution are not implemented. The [pre-OTA gate](emulator-roadmap.md#pre-ota-emulator-gate) authorizes no OTA transfer. Never rename a UF2 to BIN or fill unknown regions with assumed data.

Keep firmware, credentials, readbacks, logs, captures, device identifiers and local paths out of tracked files. Repo-internal images and runtime data belong only in ignored `scripts/emulator/emulator-tmp/`.

## What the current scripts do

- **Build:** setup uses a pinned upstream commit and the project app-only patch.
- **Configuration:** the ignored `config.yaml` selects the image, emulator, arguments, environment and limits. The standard-library reader does not require PyYAML.
- **Runtime:** start uses the configured image read-only and launches one process group under GNU `timeout` and Bubblewrap. The runtime contains a process-identity record, a log and a scratch directory.
- **Network (optional):** a `network` section in `config.yaml` attaches a virtual Wi-Fi peer and publishes TCP `6053` on loopback (`host`) or on a LAN address (`lan`, with a tracked proxy and optional mDNS responder); without it, start keeps the isolated `--unshare-net` namespace.
- **Cleanup:** stop preserves the build and source images and removes only the disposable runtime after process termination.
- **Boundary:** no supervisor, `publish.sh` or real-client `status.sh` is provided. Loader and lifecycle results are not lamp-function acceptance. See [setup](emulator-setup.md) for operation and the [roadmap](emulator-roadmap.md) for planned API work.

## Verification status

| Area | Demonstrated | Open proof |
| --- | --- | --- |
| Application input | The decrypted reference app matches an independent official ltchiptool decode byte-for-byte. Application/header CRCs and the RBL data hash pass. | Exact-byte UF2 execution, full-boot/OTA validation and a composite boot-path run. |
| Own-device image | The reconstructed archive is verified offline and remains labeled as reconstructed. Build/readback evidence is recorded in the [roadmap appendix](emulator-roadmap.md#own-device-full-dump). | Direct verified sector-0/full-range UART acquisition and physical restoration. |
| CPU/startup | The LibreTiny 1.14.0 banner and real ARM instruction execution were observed. Bounded runs completed without a fatal emulator error or reset-counter entry. | Long-duration RTOS/ESPHome stability, exact long-run instruction accounting and API behavior. |
| Lifecycle | Nine focused tests cover config, direct start/stop, limits, cleanup and failure handling. | Approved input identity, `publish.sh`, real-client `status.sh` and network-resource cleanup. |
| Wi-Fi/IP | A legacy diagnostic reached association and DHCP offer/ACK under the conditions below. | Reproduction through current scripts, a production timer correction, sustained network stability and API reachability. |
| ESPHome API | No real client exchange has been established. | Encrypted device info, entities and state subscriptions through a real client. |
| Fog/laser/motor | GPIO/PWM initialization was observed. | Before/after virtual GPIO/PWM measurements for every `covered` channel. `not virtualized` items are documented limits, not failures ([acceptance scope](emulator-roadmap.md#lamp-function-acceptance)). |
| Button | The physical cable/power/signal path is not modeled. | A test of the actual path. GPIO14 simulation alone is insufficient. |
| Bootloader/OTA/hardware | These areas are outside the app-only input. | Separate composite-image, exact-UF2 and physical-hardware validation. |
| Hardware startup | Startup was observed with the nebula and motor disconnected and the USB-C cable button non-functional. Those peripherals were not required for that startup. | Physical actuator and button operation. |

### Instruction-cap measurements

`EMU_MAX_INSNS: "0"` disables the upstream instruction cap; `wall_seconds` remains the outer limit. Instruction-limited exits were normal upstream termination, not emulator crashes.

| Check | Measured result | Interpretation |
| --- | --- | --- |
| 10M, 50M, 100M and 200M instruction caps | Every run exited with code 0 before its 30-second wall limit. Runtime increased with the cap. | The configured cap was enforced. |
| 100M versus 200M | 100M took 0.84 seconds; 200M took 1.42 seconds. | The comparison confirmed the cap as the exit cause. |
| `EMU_MAX_INSNS: "0"` | The app remained alive at 0, 5 and 15 seconds under `wall_seconds: 300`. No finish/error markers appeared; stop removed the process group and runtime. | Open-ended smoke passed. This is not a long-duration or API test. |
| System Python smoke | The run used system Python without PyYAML. Configured arguments/environment matched, the source SHA-256 stayed unchanged and the unpinned warning appeared. | Dependency-free startup passed. It does not prove approved input identity. |

### Wi-Fi result and its limits

The legacy diagnostic used an explicit timer-v2 assumption and no forced MAC write. Under those conditions, the unchanged application completed PSK derivation, association and DHCP offer/ACK in the legacy virtual-peer model.

A default `start.sh` run (no `network` section) uses `--unshare-net` and does not supply those legacy peer options, so it has not reproduced the result. A current smoke run with a `network` section and placeholder credentials confirmed the plumbing end to end: loader validation, app boot, peer attach with station/AP role negotiation and the active `6053:6053` forward. Association and DHCP still require the SSID/passphrase baked into the image, entered only in the local ignored `config.yaml`; they are never extracted, logged or committed. This does not establish real radio or Wi-Fi CCMP behavior, a production timer fix, sustained stability or a working ESPHome API.

## Public upstream baseline

Use this optional sequence only to compare the unmodified upstream project:

```sh
git clone https://github.com/openshwprojects/BekenEmulator.git
cd BekenEmulator
make -j2 cli tests
./unittests
```

These commands do not apply the project patch, create `scripts/emulator/config.yaml` or load the Evolve ESPHome app. Use [setup.sh](emulator-setup.md#install-the-emulator) for the pinned and patched project installation. The project patch is under `scripts/emulator/patches/`.

## Rules for interpreting results

- **Limits.** Keep wall time bounded and isolate project-specific runs from external networks. Positive `EMU_MAX_INSNS` values are diagnostic caps; `"0"` disables the cap, not the wall limit.
- **Validation.** Keep application/header CRC validation strict and treat unvalidated padding separately.
- **Logging.** The supplied configuration disables ESPHome logging. Missing ESPHome log lines alone do not indicate failure.
- **Defects.** Distinguish an emulator limitation from a firmware defect.
- **Firmware changes.** Do not change pins or pull-up/pull-down settings from emulator results alone. Emulator results do not approve firmware, YAML or GPIO changes.
- **Acceptance.** A log line, live PID, boot banner, DHCP lease or GPIO initialization alone is not lamp-function acceptance. Apply the [covered/not-virtualized scope](emulator-roadmap.md#lamp-function-acceptance); hardware acceptance uses its own explicitly authorized criteria.

## Next diagnostic step

1. Establish the required virtual Wi-Fi peer in roadmap phase 1.
2. Use an explicitly approved host-only path to TCP port `6053`.
3. Query a real `aioesphomeapi` client for device info, entities and state updates, then perform the covered GPIO/PWM measurements.

Host and LAN modes that share the host network namespace reduce isolation and require explicit approval. LAN publication, Android connection, mDNS discovery, composite boot and OTA checks are separate roadmap phases. No LAN or router action is authorized here.

## Cable-button boundary

The physical button is reported to be in the original USB power cable. Its electrical and signaling path has not been measured. GPIO14 is an unverified firmware hypothesis; a simulated transition does not test the physical cable. See [USB-C power-cable button](wiring.md#usb-c-power-cable-button-important).
