# Emulator roadmap

## Goal

The emulator shall operate as a **script-controlled virtual BlissLights Evolve lamp**. It shall execute the **unchanged application bytes from the verified private reference**, expose the real ESPHome API, and provide measurable virtual GPIO/PWM states for fog, laser, and motor control **for channels actually virtualized by the emulator**. Physical actuator behavior is outside emulator acceptance. A local rebuild, synthetic API server, boot banner, DHCP lease, or live PID does not satisfy this goal.

## Current implementation status

**2026-12-28 · [Own-device full dump](#own-device-full-dump) closed via the verified reconstruction alternative.** The private archive contains a full-size image of the recovered ESPHome installation. Direct full-range UART acquisition remains unverified. Emulator boot and physical restoration are separate tests.

Established now: the pinned app-only build, local YAML configuration read with the Python standard library, the fixed portable `scripts/emulator/emulator-tmp/` tree, argument-free start/stop, a small strict config reader, direct process launch under GNU `timeout`, command-specific dependency preflight, optional external SHA-256 pin, strict loader checks, LibreTiny banner smoke, and verified cleanup. The default `emulator_env.EMU_MAX_INSNS` is `"0"` (upstream unlimited), while `wall_seconds: 300` remains the outer bound. A real app-image start with the dependency-free runner and system Python without PyYAML completed loader validation, passed 0-, 5-, and 15-second alive checks with the configured command and environment and an unchanged source hash, and stopped with clean runtime removal. Nine focused public tests cover strict YAML round-trips, direct start and idempotent stop, invalid input, wall limits, startup cleanup, unknown runtime files, YAML setup provisioning, active-run setup refusal, missing commands, and concurrent start/stop. This real-app run was unpinned and emitted the expected warning; the short smoke does not prove approved input identity, long-duration stability, or API acceptance. Detailed evidence and limits are recorded in [Emulator-assisted firmware diagnosis](emulator.md).

Not established: real ESPHome `publish`/client `status`, device info/entities/states, command-driven fog/laser/motor measurements, button behavior, bootloader/OTA, an exact-byte UF2 pre-OTA gate, radio performance, long-duration stability, LAN publication, Android discovery, and physical hardware acceptance. The covered emulator criteria below remain open; non-virtualizable properties follow the separate scope rule below instead of becoming emulator failures.

## Lamp service interface

Use the [setup guide](emulator-setup.md) to prepare the emulator, then set `app_image` in the ignored `config.yaml` to the valid private app container.

```bash
scripts/emulator/setup.sh
# Edit scripts/emulator/config.yaml and set app_image before start.sh.
scripts/emulator/start.sh
scripts/emulator/stop.sh
```

The following lamp-service commands are planned. Their public command scripts shall be argument-free; network and client settings shall come from the ignored local `scripts/emulator/config.yaml`.

```bash
scripts/emulator/start.sh
scripts/emulator/publish.sh
scripts/emulator/status.sh
scripts/emulator/stop.sh
```

The reference input shall resolve byte-for-byte to the application in the verified private Evolve UF2. The current start input is the complete encoded BK7231N app container, not a renamed UF2 or partial dump. A UF2 shall not be renamed to BIN, replaced by a rebuild, or completed with assumed flash contents. App image, emulator path, emulator arguments/environment, and lifecycle limits come from the mandatory `config.yaml`; no path exports or start/stop arguments are used. The argument list contains one `{app_image}` placeholder, and the small runner resolves it before starting the configured command directly under GNU `timeout`. A missing config or invalid `app_image` aborts before runtime creation. Start binds the configured image directly read-only and does not copy, rename, search for, or assume an image.

Planned config additions, not implemented by the current scripts:

```yaml
api_encryption_key: null
network:
  mode: host
  host_address: 127.0.0.1
  port: 6053
  wifi_role: auto
  wifi_ssid: null
  wifi_passphrase: null
  mdns_enabled: false
```

`port` applies to both the emulated API and its host publication, giving `6053:6053`. The emulated lamp contract takes precedence over host mapping and synthetic test fixtures. If TCP port `6053` is unavailable, preflight shall fail; an alternate host port requires explicit configuration and must be labeled as non-standard, never as a silent fallback.

`wifi_role`, `wifi_ssid`, and `wifi_passphrase` are placeholders for the private virtual-peer settings required by the actual image. The API key and Wi-Fi passphrase must never be logged; the upstream CLI's process-argument exposure must be reviewed before a real credentialed run.

`mode: "host"` is the first real-client proof path. `mode: "lan"` requires a separate explicit approval, an explicitly configured non-loopback host LAN address, and a correspondingly scoped host proxy and firewall rule. `mdns_enabled` controls a separate host-side advertisement. `--net-out`, cloud access, and router administration are not part of this plan.

Upstream Wi-Fi peers and port forwards are attached at emulator startup, so `start.sh` must read the network config before launch; `publish.sh` must not reconfigure or restart a running emulator. With no `network` config, the current `--unshare-net` behavior remains unchanged. Host and LAN modes intentionally share the host network namespace: the upstream forward binds only to host loopback, and only the separately managed LAN proxy may bind the approved host LAN address. This reduces the network isolation of the emulator binary and therefore requires explicit approval. The implementation shall record and clean up the emulator, proxy, and mDNS processes independently.

Implementation order: first establish the required virtual Wi-Fi peer; then add config validation and command-specific preflight; then implement `publish`/`status` with minimal smoke checks; then prove a real `aioesphomeapi` exchange in host mode. Only after that may separately approved LAN manual connection, mDNS discovery, and Android identity confirmation follow. The real client and optional mDNS dependencies shall be pinned in an ignored virtual environment under `emulator-tmp/`, not installed globally. Package download or installation requires separate approval.

| Command | Required behavior | Acceptance evidence |
| --- | --- | --- |
| `start` | Require `config.yaml`; validate its exact app container and the mandatory internal format/CRC/RBL checks; apply an external SHA-256 pin only when configured; create `emulator-tmp/runtime/`; bind the source directly read-only without copying it; start a bounded emulator with the configured network mode; record PID/log and cleanup state. | Input checks and one process-identity record are kept in the ignored portable runtime, GNU `timeout` enforces the configured wall limit, and the emulator starts without a supervisor or separate launch/state files. An unpinned diagnostic start is explicitly marked and does not prove approved input identity. |
| `publish` | Establish the required virtual Wi-Fi peer and publish emulated API TCP port `6053` through the configured path. The planned mapping is `6053:6053` on host and device; LAN mode additionally requires an explicitly approved host-address proxy. | A real client connects through the configured host address and port. TCP reachability alone is not API acceptance. |
| `status` | Query a real `aioesphomeapi` client with the private API key from `config.yaml`; a PID or open socket alone is insufficient. | `connect()` and `device_info_and_list_entities()` return compatible device info and a non-empty entity list. |
| `stop` | Terminate the recorded processes and remove forwarding, publication, and temporary runtime resources; clean up on errors/signals and be idempotent. | Processes, API port/forwarder, any mDNS advertisement, and `emulator-tmp/runtime/` are verifiably gone; build and source images remain. |

### Android client findings and network plan

Read-only source inspection of [the Android app](https://github.com/Tooelite/blisslight-evolve-esphome-android/tree/3380815e34a02d20f4ba8de080c21267bfbee408) established the following interface; this was not an Android runtime test:

- The [app guide](https://github.com/Tooelite/blisslight-evolve-esphome-android/blob/3380815e34a02d20f4ba8de080c21267bfbee408/README.md) documents manual hostname/IP entry, a separately configurable port with default `6053`, the private `api.encryption.key`, and confirmation of the reported device identity. It requires encrypted ESPHome Native API version 1.20 or newer.
- [EspHomeDiscovery.kt](https://github.com/Tooelite/blisslight-evolve-esphome-android/blob/3380815e34a02d20f4ba8de080c21267bfbee408/app/src/main/java/dev/evolve/data/esphome/EspHomeDiscovery.kt) uses Android `NsdManager` DNS-SD for `_esphomelib._tcp.`, resolves the advertised host and port, and rejects loopback addresses. [Endpoint.kt](https://github.com/Tooelite/blisslight-evolve-esphome-android/blob/3380815e34a02d20f4ba8de080c21267bfbee408/app/src/main/java/dev/evolve/data/esphome/Endpoint.kt) accepts ports `1..65535` and validates a 32-byte non-zero encryption key.

Consequently, manual Android testing needs only the approved host LAN address, TCP port `6053`, and the same private API key after the real API works. "Find lamp" additionally needs a host-side mDNS responder on UDP port `5353`, advertising `_esphomelib._tcp.`, the non-loopback host LAN address, and TCP port `6053`. BekenEmulator has mDNS packet logging but no established ESPHome discovery responder. A separate router client with its own IP/MAC is not required. LAN publication, the host proxy, firewall changes, mDNS, and any router access each require explicit approval.

Lifecycle acceptance requires `start → publish → status` to expose device info and entities through a real client, followed by `stop` with verified removal of the processes, API port/forwarder, publication, and portable runtime resources. Manual Android connection and mDNS discovery are subsequent separate checks. The current app-only start/stop smoke does not satisfy this lifecycle acceptance because `publish` and real-client `status` remain unimplemented.

## Lamp-function acceptance

**Scope rule.** Emulator acceptance is limited to capabilities actually virtualized and measurable in the pinned emulator. Before each acceptance run, freeze a coverage matrix for the API and every fog, laser, and motor GPIO/PWM channel. Record each item as `covered`, including its command, pin or signal, and expected before/after measurement, or as `not virtualized`, including the reason and the affected property. A failed `covered` test may not be reclassified afterwards to obtain a pass.

| Coverage state | Meaning | Effect on emulator acceptance |
| --- | --- | --- |
| `covered` | The capability is implemented and can be measured in the emulator. | Every covered test shall be executed with the unchanged reference and shall meet its frozen expected result. |
| `not virtualized` | The capability or physical property cannot be represented or measured in the emulator. | Document the coverage limit. It is neither a failed test nor a blocker for this emulator acceptance. |

When every `covered` test passes, the emulator acceptance passes within this declared scope; `not virtualized` entries do not prevent that pass. A separate hardware acceptance may evaluate physical properties under its own explicitly authorized criteria. It is a different acceptance layer and does not change the emulator result.

For items marked `covered`, the lamp-function tests are:

- A bounded run continues without a reset loop or emulator run error.
- `connect()`, `device_info_and_list_entities()`, and `subscribe_states()` return device info, a non-empty entity list, and at least one real state update.
- For every covered fog, laser, or motor channel, a separate command through the real API produces a documented, reproducible before/after virtual GPIO/PWM measurement at the defined interface. For a GPIO-only acceptance, this is sufficient for the covered **control-signal criterion**; it is not a measurement of physical actuator behavior. A log line, GPIO initialization, or live PID alone is insufficient.
- Physical USB-C cable-button behavior is outside the emulator scope until its actual power/signal path is established; a GPIO14 simulation alone is not physical proof and is not a hard abort criterion.

App-only boot, association/DHCP, GPIO initialization, or a live process does not satisfy these covered tests.

**Peripheral and physical limits.** The emulator has no physical nebula, motor, or laser. It does not prove motor movement, load-dependent electrical behavior, laser optical output or power, and hardware safety. Virtual GPIO/PWM measurements, where implemented, are control-signal evidence only. Non-virtualized properties are outside the emulator scope as defined above, not hard abort criteria. A previous observation on the project's own device recorded startup with the nebula and motor disconnected and the USB-C cable button non-functional; the firmware did not require those actuators for startup. This supports boot-path testing only and is not evidence of physical actuator operation.

## Composite-image boot-path diagnosis

A separately labeled composite input extends emulator coverage beyond the app-only run after lamp-function acceptance. The [reconstructed own-device image](#own-device-full-dump) is also planned for a separately labeled diagnostic run after lamp-function acceptance; it is not an input for the current app-only `start.sh`.

**Composite construction.** Copy the public 2 MiB donor dump from `firmware/recovery/` and replace only the app partition (offset `0x011000`, Tuya default layout) with the decrypted application from the verified private reference UF2, applying Beken CRC16 striping exactly as ltchiptool does on hardware. Bootloader, OTA/download, calibration, and storage regions remain unchanged donor bytes. A simple byte concatenation, a UF2 renamed to BIN, or padding with assumed contents is not a composite under this section.

| Step | Required behavior | Acceptance evidence |
| --- | --- | --- |
| Donor verification | Extract the archive and verify the raw dump byte-for-byte against the [documented SHA-256](../firmware/recovery/SHA256SUMS) before copying. | Verified hash recorded in the ignored portable runtime. |
| App insertion | Insert the reference application at the app partition with correct CRC16 striping; all other regions unchanged. | App bytes re-verified byte-for-byte against the reference UF2 after insertion. |
| Boot-path run | A bounded, isolated run boots the composite: the bootloader validates RBL header/CRCs and transfers control to the ESPHome application. | UART transcript shows bootloader validation and application start, without emulator run error or reset-counter entry. |

**Scope and labeling.** The composite is a synthetic diagnostic input: donor base plus reference application. It is not a dump of any physical device and does not establish device-specific behavior (calibration, MAC), radio behavior, or the OTA write path; the OTA path into the download partition requires a separate bounded test with its own acceptance criteria. The composite contains the private reference application and must stay out of tracked files. Any copy inside this checkout is confined to ignored `scripts/emulator/emulator-tmp/`, subject to the rules in [Emulator-assisted firmware diagnosis](emulator.md).

## Own-device full dump

**Closed on 28 December 2026 with a reconstructed 2 MiB ESPHome image.** A direct, verified read of sector 0 remains unavailable. Label the image as reconstructed in every emulator result. [Acquisition and verification](bootloader-reconstruction.md) · [UART backup procedures](flash.md#uart-backup-procedures)

| Acceptance check | Result |
| --- | --- |
| Account for every flash range | The first 510 bytes came from a matching reference. All remaining bytes came from the projector. The complete bootloader matched the verified recovery donor. |
| Verify the image and preserve provenance | Bootloader frame and RBL checks passed. The private archive was unpacked and verified. It includes the image, provenance and region hashes. |
| Identify the installed application | Both UF2 write regions matched the reference build. The archived YAML uses GPIO14 with `INPUT_PULLDOWN_16` and `inverted: false`. |
| Identify the failed OTA image | The download area starts with 4 KiB of erased bytes. No complete failed image could be identified in the remaining data. |

**Next step.** After [lamp-function acceptance](#lamp-function-acceptance), run the [boot-path checks](#composite-image-boot-path-diagnosis) with the input identified in the result. Physical restoration, OTA acceptance and button operation remain separate checks. Keep all device images, logs and identifiers out of tracked files; user-provided repo-internal images and disposable emulator logs/runtime state inside this checkout stay inside ignored `scripts/emulator/emulator-tmp/`.

## Cable-button evidence base

External findings about the USB-C cable button, collected on 2026-12-27. They inform emulator tests; they do not replace physical validation of the project's own device.

**External empirical evidence (same model).** In the [Elektroda build thread](https://www.elektroda.com/rtvforum/topic3984240.html) for this projector, Dawk323 (source of the reference configuration and the recovery dump) reports the cable button working on GPIO14 under OpenBeken (`"14": "Btn;5"`) and under ESPHome; helge1 confirmed the shared ESPHome configuration as working. The working reference configures the pin as `INPUT_PULLDOWN_16` with `inverted: false`, implying a line that idles LOW and reads HIGH while pressed. The same pin set is recorded in the [OpenBeken device database](https://github.com/OpenBekenIOT/webapp/commit/6e8ab382203a3cbe449f829a518a8ab31ac0e7af) for `SKY-EVOLVE-B-RCWB`. GPIO14 has external empirical support as the cable-button input line; it remains unvalidated on the project's own device.

**Consequences for virtual button tests.**

- A virtual GPIO14 LOW→HIGH transition models the externally evidenced line behavior; a HIGH→LOW transition does not.
- A simulated press remains a firmware-level model of an evidenced input line. It does not establish the physical power/signal path of the project's own cable, so the lamp-function exclusion of the cable button is unchanged.
**Deployment findings.** The private build records and readback establish the installed configuration.

1. **Reference build input.** The archived reference YAML configures Star Button on GPIO14 with `INPUT_PULLDOWN_16` and `inverted: false`. The temporary active-low template edit on 27 December 2026 was reverted.
2. **Recovery and OTA.** Both regions written by the recovery UF2 match the installed bytes. The OTA area retains no identifiable complete failed image. A negative search cannot establish what ran before recovery.
3. **Still open.** Verify the entity and its behavior, then check the cable, receptacle, GPIO14 signal path and hardware variant. The configuration alone does not establish physical button operation. The [pre-OTA emulator gate](#pre-ota-emulator-gate) remains open.

**Cable-button LED.** The cable-button assembly contains an LED that the stock firmware drove and that stopped working after third-party flashing (thread report). GPIO15 (`P15`, module pin 21) is an unverified candidate for its drive line; the [Tuya CBU datasheet](https://developer.tuya.com/en/docs/iot/cbu-module-datasheet?id=Ka07pykl5dk4u) documents P15 only as a common GPIO reusable as SPI_CS. An emulator run of the stock application (see [Composite-image boot-path diagnosis](#composite-image-boot-path-diagnosis) or the own-device dump) may observe which GPIOs the stock firmware configures.

**Architecture boundaries.** The projector is a Wi-Fi-module-only design without a TuyaMCU (confirmed in the thread): the button is a direct GPIO line, not a UART protocol. No public Tuya or BlissLights documentation describes the cable-button integration, and the patents listed for the Sky Lite Evolve (US 7,641,345; US 8,057,045; US 11,408,573, [BlissLights patent page](https://blisslights.com/pages/patents)) cover optics. The stock firmware powers on when connected, and the ESPHome firmware exposes full software on/off; the proprietary cable is required for the button itself and, under the stock firmware, for pairing.

## Pre-OTA emulator gate

**Incident.** An OTA update on 2026-12-27 soft-bricked the lamp. UART recovery restored the application. The remaining OTA data could not establish the cause.

**Requirement.** Every UF2 application image intended for transfer to the projector must pass the emulator gate below before the transfer. The exact bytes that will be transferred are the bytes that are tested.

| Stage | Required behavior | Acceptance evidence |
| --- | --- | --- |
| Exact-byte UF2 minimum gate (**not implemented**) | Validate the UF2 metadata and flash address ranges for BK7231N, record the file hash, then execute the exact UF2 bytes intended for transfer in a bounded, isolated emulator run. | No fatal emulator error and no reset loop or reset-counter entry; hash and run limits recorded in the ignored portable runtime. |
| Exact-byte UF2 full gate (**not implemented**; after lamp-function acceptance) | Additionally publish the API over the explicitly approved host or LAN path and query it with a real `aioesphomeapi` client. | `connect()` and `device_info_and_list_entities()` return device info and a non-empty entity list for the exact image. |

**No OTA transfer is currently authorized by this emulator roadmap.** The current scripts accept only one fixed-size encoded app container and explicitly reject UF2; they do not validate UF2 metadata or flash ranges and do not execute the exact UF2 bytes. A verified UF2-to-app-container conversion may support a separately labeled app-only diagnosis only when its byte relationship is proven, but it must not be represented as exact UF2 execution or used as OTA approval.

Once the required gate exists, an OTA transfer is performed only for an image that passed it. A failed gate is a finding about the image, not a firmware defect claim; diagnose it separately. The gate does not replace the image checks in the OTA guide and does not establish radio behavior.

## YAML comparison acceptance

YAML variants are evaluated only after lamp-function acceptance.

1. Freeze the emulator build, reference input, network, client, command sequence, and runtime limits.
2. Run the unchanged reference and a minimal, separately named YAML variant under identical conditions with the same test script.
3. Compare device info, entities, states, and before/after GPIO/PWM traces. Attribute only reproducible differences to YAML.
4. Require separate explicit hardware authorization, backup, and flash/readback verification before any physical transfer.

## Technical limits

An app-only input is not a complete 2 MiB flash dump and does not establish bootloader/OTA behavior. Emulator results do not establish radio performance, electrical stability, physical laser output, motor movement, or hardware release.

Technical background: [Emulator-assisted firmware diagnosis](emulator.md).
