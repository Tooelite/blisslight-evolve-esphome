# Emulator roadmap

## Goal

The emulator shall operate as a **script-controlled virtual BlissLights Evolve lamp**. It shall execute the **unchanged application bytes from the verified private reference**, expose the real ESPHome API, and provide measurable virtual GPIO/PWM states for fog, laser, and motor control **for channels actually virtualized by the emulator**. Physical actuator behavior is outside emulator acceptance. A local rebuild, synthetic API server, boot banner, DHCP lease, or live PID does not satisfy this goal.

## Current implementation status

**2026-12-28 · [Own-device full dump](#own-device-full-dump) closed via the verified reconstruction alternative.** The private archive contains a full-size image of the recovered ESPHome installation. Direct full-range UART acquisition remains unverified. Emulator boot and physical restoration are separate tests.

Established now: the pinned app-only build, local JSON configuration, fixed `scripts/emulator/emulator-tmp/` build tree, argument-free start/stop, command-specific dependency preflight, optional external SHA-256 pin, external private runtime, strict loader checks, LibreTiny banner smoke, and verified cleanup. 23 public lifecycle tests cover configuration, missing-command handling without side effects, sandbox tamper resistance, fail-closed state handling, concurrency, active-run setup refusal, and rollback. These are script-lifecycle and app-only smoke results only.

Not established: real ESPHome `publish`/client `status`, device info/entities/states, command-driven fog/laser/motor measurements, button behavior, bootloader/OTA, an exact-byte UF2 pre-OTA gate, radio performance, sustained stability, and physical hardware acceptance. The covered emulator criteria below remain open; non-virtualizable properties follow the separate scope rule below instead of becoming emulator failures.

## Lamp service interface

Use the [setup guide](emulator-setup.md) to prepare the private app container. Replace the example path with its absolute path.

```bash
scripts/emulator/setup.sh --app-image /absolute/external/path/to/app-container.rbl
scripts/emulator/start.sh
scripts/emulator/stop.sh
```

The following lamp-service commands are planned.

```bash
emulator-lamp publish --mode loopback
emulator-lamp status
```

The reference input shall resolve byte-for-byte to the application in the verified private Evolve UF2. The current start input is the complete encoded BK7231N app container, not a renamed UF2 or partial dump. A UF2 shall not be renamed to BIN, replaced by a rebuild, or completed with assumed flash contents. App image and emulator path come from the ignored local `scripts/emulator/config.json`; no path exports or start/stop path arguments are used.

| Command | Required behavior | Acceptance evidence |
| --- | --- | --- |
| `start` | Validate the configured app container and its mandatory internal format/CRC/RBL checks; apply an external SHA-256 pin only when configured; create an external private runtime; start a bounded emulator and isolated network; record PID/log and cleanup state. | Input checks and limits are recorded in the external private runtime, and the emulator starts within those limits. An unpinned diagnostic start is explicitly marked and does not prove approved input identity. |
| `publish` | Publish API TCP port `6053` only through an explicitly approved path. The loopback test mode is `127.0.0.1:16053` to emulated `6053`, with client and emulator in the same `bwrap --unshare-net` namespace. | A real client connects through the published address. |
| `status` | Query a real `aioesphomeapi` client; a PID or open socket alone is insufficient. | `connect()` and `device_info_and_list_entities()` return device info and a non-empty entity list. |
| `stop` | Terminate the recorded process and remove forwarding, publication, and temporary runtime resources; clean up on errors/signals and be idempotent. | Process, API port/forwarder, any mDNS advertisement, and temporary runtime resources are verifiably gone. |

TCP reachability and mDNS discovery are separate checks. mDNS support in BekenEmulator is unproven; a host-side responder, LAN publication, `--net-out`, cloud access, or FRITZ!Box access requires separate explicit network approval.

Lifecycle acceptance requires `start → publish → status` to expose device info and entities through a real client, followed by `stop` with verified removal of the process, API port/forwarder, publication, and temporary runtime resources. The current app-only start/stop smoke does not satisfy this lifecycle acceptance because `publish` and real-client `status` remain unimplemented.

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
| Donor verification | Extract the archive and verify the raw dump byte-for-byte against the [documented SHA-256](../firmware/recovery/SHA256SUMS) before copying. | Verified hash recorded in the private runtime. |
| App insertion | Insert the reference application at the app partition with correct CRC16 striping; all other regions unchanged. | App bytes re-verified byte-for-byte against the reference UF2 after insertion. |
| Boot-path run | A bounded, isolated run boots the composite: the bootloader validates RBL header/CRCs and transfers control to the ESPHome application. | UART transcript shows bootloader validation and application start, without emulator run error or reset-counter entry. |

**Scope and labeling.** The composite is a synthetic diagnostic input: donor base plus reference application. It is not a dump of any physical device and does not establish device-specific behavior (calibration, MAC), radio behavior, or the OTA write path; the OTA path into the download partition requires a separate bounded test with its own acceptance criteria. The composite contains the private reference application and stays outside this repository, subject to the rules in [Emulator-assisted firmware diagnosis](emulator.md).

## Own-device full dump

**Closed on 28 December 2026 with a reconstructed 2 MiB ESPHome image.** A direct, verified read of sector 0 remains unavailable. Label the image as reconstructed in every emulator result. [Acquisition and verification](bootloader-reconstruction.md) · [UART backup procedures](flash.md#uart-backup-procedures)

| Acceptance check | Result |
| --- | --- |
| Account for every flash range | The first 510 bytes came from a matching reference. All remaining bytes came from the projector. The complete bootloader matched the verified recovery donor. |
| Verify the image and preserve provenance | Bootloader frame and RBL checks passed. The private archive was unpacked and verified. It includes the image, provenance and region hashes. |
| Identify the installed application | Both UF2 write regions matched the reference build. The archived YAML uses GPIO14 with `INPUT_PULLDOWN_16` and `inverted: false`. |
| Identify the failed OTA image | The download area starts with 4 KiB of erased bytes. No complete failed image could be identified in the remaining data. |

**Next step.** After [lamp-function acceptance](#lamp-function-acceptance), run the [boot-path checks](#composite-image-boot-path-diagnosis) with the input identified in the result. Physical restoration, OTA acceptance and button operation remain separate checks. Keep all device images, logs and identifiers outside the repository.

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
| Exact-byte UF2 minimum gate (**not implemented**) | Validate the UF2 metadata and flash address ranges for BK7231N, record the file hash, then execute the exact UF2 bytes intended for transfer in a bounded, isolated emulator run. | No fatal emulator error and no reset loop or reset-counter entry; hash and run limits recorded in the private runtime. |
| Exact-byte UF2 full gate (**not implemented**; after lamp-function acceptance) | Additionally publish the API over the approved loopback path and query it with a real `aioesphomeapi` client. | `connect()` and `device_info_and_list_entities()` return device info and a non-empty entity list for the exact image. |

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
