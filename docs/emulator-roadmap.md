# Emulator roadmap

This roadmap applies to the **BlissLights Evolve SKY-EVOLVE-B-RCWB** with a **Tuya CBU / BK7231N** module. It turns the current app-only process smoke into a script-controlled virtual Evolve. Each phase has its own acceptance evidence; a later phase does not retroactively satisfy an earlier one.

[Target](#target) · [Status](#status-and-next-action) · [Lamp acceptance](#lamp-function-acceptance) · [Pre-OTA gate](#pre-ota-emulator-gate) · [Reference evidence](#reference-evidence)

## Target

The emulator shall execute the unchanged application bytes from the verified private reference and expose the behavior of a real Evolve lamp within the capabilities actually virtualized by the emulator. The target provides:

- A real encrypted ESPHome API with device info, entities and state updates.
- Reproducible virtual GPIO/PWM measurements for every covered fog, laser and motor channel.
- Argument-free `start`, `publish`, `status` and `stop` commands with verified cleanup.

A local rebuild, synthetic API server, boot banner, DHCP lease or live PID does not satisfy this goal. Physical actuator behavior requires separate hardware acceptance under its own explicitly authorized criteria.

## Status and next action

| Workstream | Current state | Next proof |
| --- | --- | --- |
| Setup and lifecycle | Pinned build, strict local YAML, isolated argument-free start/stop and nine focused tests are implemented. | Preserve this behavior while adding network resources and cleanup. |
| App-only startup | Loader, CRC/RBL checks and 0/5/15-second alive checks pass. Long-duration stability remains unproven, and the unpinned smoke does not establish approved identity. | Use the validated input for the real-client test in phase 3. |
| Own-device image | The 2 MiB image is reconstructed and verified offline. Direct sector-0/full-range acquisition and physical restoration remain unproven. [Evidence](#own-device-full-dump) | Keep the reconstructed label and use the image only for the separately labeled phase 6a diagnosis after phase 4. |
| Wi-Fi and ESPHome API | Current start uses `--unshare-net`. `publish.sh` and `status.sh` do not exist, and no real client exchange has been established. | Complete phases 1 to 3. |
| Lamp functions | GPIO/PWM initialization was observed, but no command-driven before/after measurements exist. | Complete phase 4 for every covered channel. |
| LAN and Android | No LAN publication, mDNS advertisement or Android runtime test exists. | Complete phase 5 only after the host API works and separate approval is granted. |
| Bootloader, OTA and YAML | App-only input cannot validate these areas. Composite boot, the exact-byte UF2 gate and YAML comparison are not implemented. | Schedule phase 6a, phase 6c and the full phase 6b gate after phase 4; require the minimum phase 6b gate before any OTA. |
| Long-duration stability | Only short bounded smokes exist. Exact long-run instruction accounting and sustained RTOS/ESPHome behavior remain unproven. | After phase 4, define and run a bounded long-duration test; record duration, instructions, resets/errors and cleanup. |
| Radio and physical hardware | Real radio performance and physical behavior are not established by the current smoke. | Keep these as separate radio and hardware validation, not as implicit emulator claims. |

The available commands are:

```bash
scripts/emulator/setup.sh
scripts/emulator/start.sh
scripts/emulator/stop.sh
```

Set `app_image` in the ignored `scripts/emulator/config.yaml` before start. The [setup guide](emulator-setup.md) defines the accepted input and current keys; [verification status](emulator.md#verification-status) records the evidence and its limits.

**Next action:** begin with phase 1, the required virtual Wi-Fi peer. Before using an explicitly approved host-only publication path or any host/LAN network-namespace sharing, obtain the required approval. No LAN publication, firewall change or router access is authorized by this roadmap.

**Dependencies:**

- Phases 1 to 3 are sequential. Phases 4 and 5 branch from phase 3; phase 5 also needs separate approval and is independent of phase 4.
- Phase 6a, phase 6c and the full gate in phase 6b follow phase 4. The minimum gate in phase 6b is independently required before any OTA.
- Phases 6a to 6c are separate work packages, not a mandatory sequence.

## Wi-Fi peer and network config

**Phase 1 - Establish the network foundation.**

The actual application requires a virtual Wi-Fi peer before its API can work. A legacy diagnostic reached association and DHCP under an explicit timer-v2 assumption and without a forced MAC write. Current `start.sh` has not reproduced that result, so the peer and any required timer correction must be established through the current scripts rather than assumed from the old observation.

1. Identify the peer settings required by the actual image and the pinned emulator. Keep the SSID, passphrase and API key private.
2. Add network config validation and command-specific preflight. The current strict reader does not accept the planned keys below.
3. Attach Wi-Fi peers and port forwards at emulator startup. `start.sh` must read network config before launch; without network config, the current `--unshare-net` behavior remains unchanged.
4. Reproduce the required association and DHCP exchange through the current scripts. Treat this as network setup evidence, not proof of real radio, Wi-Fi CCMP or ESPHome API behavior.

Planned config additions for phases 1 to 3, not accepted by the current reader:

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

| Planned key | Meaning |
| --- | --- |
| `api_encryption_key` | Private key for the real ESPHome client; `null` until configured. |
| `network.mode` | `host` for the first approved host-only proof; `lan` only after separate approval. |
| `network.host_address` | Loopback for the host proof; an explicitly approved non-loopback address for LAN. |
| `network.port` | TCP `6053` on both the emulated lamp and its host publication. |
| `wifi_role`, `wifi_ssid`, `wifi_passphrase` | Private virtual-peer settings required by the actual image; `null` marks an unconfigured value, not a public credential. |
| `network.mdns_enabled` | Controls the separate phase-5 discovery advertisement; it remains disabled until that approved test. |

Before a credentialed run, review the upstream CLI's process-argument exposure. Never log the API key or Wi-Fi passphrase.

**Phase acceptance:** the extended scripts shall establish the required virtual peer and clean it up reliably. A packet log or DHCP lease alone does not complete the later API phases.

## Host API publication

**Phase 2 - Publish the lamp on its own API port.**

The emulated lamp contract takes precedence over host mapping and synthetic fixtures. The API shall use TCP port `6053` on both the emulated lamp and its host publication (`6053:6053`). If that port is unavailable, preflight shall fail. An alternate host port requires explicit configuration and a non-standard label; it must never be a silent fallback.

Implement `publish.sh` as an argument-free command that reads the ignored local config. Host mode is the first proof path through `127.0.0.1:6053` and requires an explicitly approved host-only path. Because upstream peers and forwards attach at startup, `publish.sh` must not reconfigure or restart a running emulator.

**Phase acceptance:** a real client can connect through the configured host address and TCP port `6053`. TCP reachability alone is insufficient; phase 3 must prove the ESPHome protocol exchange.

## Real-client status

**Phase 3 - Prove the ESPHome API with a real client.**

Implement `status.sh` with a real `aioesphomeapi` client and the private `api_encryption_key` from the local config. The target command interface is:

```bash
scripts/emulator/start.sh
scripts/emulator/publish.sh
scripts/emulator/status.sh
scripts/emulator/stop.sh
```

All four commands shall be argument-free and read their settings from the ignored local config. These are target acceptance criteria, not a description of commands already implemented.

| Command | Required acceptance evidence |
| --- | --- |
| `start` | Validate the exact input and internal format/CRC/RBL checks, apply an external SHA-256 pin only when configured, bind the source read-only, and start the configured network mode under GNU `timeout`. Keep one process-identity record, the log and the cleanup information required by stop in the ignored runtime. An unpinned start is labeled and does not prove approved identity. |
| `publish` | Establish the required virtual peer and publish TCP `6053` through the configured path. A real client connects through that address and port; TCP reachability alone is insufficient. |
| `status` | Use the private key from `config.yaml`. `connect()` and `device_info_and_list_entities()` return compatible device info and a non-empty entity list. A PID or open socket is insufficient. |
| `stop` | Clean up idempotently on success, errors and signals. Emulator, forwarder, API port and any mDNS advertisement are gone; runtime is removed; build and source images remain. |

Lifecycle acceptance is `start -> publish -> status -> stop` with real device info and entities, followed by verified resource removal. A supervisor-free start is only lifecycle evidence; it does not satisfy API or lamp-function acceptance. The current app-only start/stop smoke does not satisfy the complete lifecycle.

### Isolation and resource cleanup

Planned host and LAN modes share the host network namespace and therefore reduce the emulator's isolation. This sharing requires explicit approval for either mode. The upstream forward may bind only to host loopback. A separately managed LAN proxy may bind the approved LAN address in phase 5.

Record and clean up the emulator, proxy and mDNS processes independently. When later phases add hash, provenance or network records, update the recognized runtime-file manifest and stop cleanup in the same change. Every new evidence file needs an owner and a cleanup rule; stop must not silently delete unknown files.

`--net-out`, cloud access and router administration are outside this plan.

Pin real-client and optional mDNS dependencies in an ignored virtual environment under `emulator-tmp/`, not globally. Package download or installation requires separate approval.

## Lamp-function acceptance

**Phase 4 - Measure every capability that the emulator actually virtualizes.**

Freeze a coverage matrix before the acceptance run. Include the API and every fog, laser and motor GPIO/PWM channel, with its command, pin or signal, and expected before/after measurement.

| Classification | Meaning | Effect on acceptance |
| --- | --- | --- |
| `covered` | The emulator implements the capability and the defined interface can measure it. | Every covered test shall pass with the unchanged reference and its frozen expected result. |
| `not virtualized` | The emulator cannot represent or measure the capability or physical property. | Document the reason and affected property. It is neither a failed test nor a blocker. |

A failed `covered` test may not be reclassified afterwards to obtain a pass. When every `covered` test passes, emulator acceptance passes within this declared scope; `not virtualized` entries do not prevent that pass. Separate hardware acceptance uses its own explicitly authorized criteria and does not change the emulator result.

Required evidence:

1. A bounded run continues without a reset loop or emulator run error.
2. Real `connect()`, `device_info_and_list_entities()` and `subscribe_states()` calls return compatible device info, a non-empty entity list and at least one real state update.
3. For every covered fog, laser or motor channel, a separate real-API command produces a documented, reproducible before/after virtual GPIO/PWM measurement at the defined interface.
4. Every non-virtualized property has a documented reason and affected behavior.

A log line, GPIO initialization or live PID alone is insufficient. GPIO-only evidence satisfies the covered control-signal criterion, not physical actuator behavior.

### Physical limits

The emulator has no physical nebula, motor or laser. Motor movement, laser optical output or power, electrical load behavior and hardware safety remain hardware tests. Physical USB-C cable-button behavior is outside emulator scope until its actual power/signal path is established; a GPIO14 simulation is not a hard abort criterion.

## LAN and Android acceptance

**Phase 5 - Test the approved client paths after the host API works.**

For this phase, set `network.mode: lan` only after separate explicit approval. LAN mode also requires a configured non-loopback host LAN address and a correspondingly scoped host proxy and firewall rule.

Manual Android connection uses the approved host address, TCP port `6053` and `api.encryption.key` from the matching private firmware YAML, mapped to `api_encryption_key` in the emulator config. The Android app guide documents `6053` as its default port. The key must be 32 bytes and non-zero. The app requires encrypted ESPHome Native API version 1.20 or newer, and the reported device identity must be confirmed. Endpoint validation accepts ports `1..65535`, but the project contract remains TCP `6053`. These are source findings, not an Android runtime test. A separate router client with its own IP/MAC is not required.

For the separate "Find lamp" discovery test, set `network.mdns_enabled: true`. A host-side mDNS responder shall use UDP port `5353` and advertise `_esphomelib._tcp.`, the approved non-loopback host address and TCP port `6053`. Android's `NsdManager` resolves that service and rejects loopback addresses. BekenEmulator has mDNS packet logging, but no ESPHome discovery responder is established.

LAN publication, the host proxy, firewall changes, mDNS and any router access each require explicit approval. Manual connection and mDNS discovery are separate acceptance checks.

Android source references:

- [App guide](https://github.com/Tooelite/blisslight-evolve-esphome-android/blob/3380815e34a02d20f4ba8de080c21267bfbee408/README.md)
- [Discovery implementation](https://github.com/Tooelite/blisslight-evolve-esphome-android/blob/3380815e34a02d20f4ba8de080c21267bfbee408/app/src/main/java/dev/evolve/data/esphome/EspHomeDiscovery.kt)
- [Endpoint validation](https://github.com/Tooelite/blisslight-evolve-esphome-android/blob/3380815e34a02d20f4ba8de080c21267bfbee408/app/src/main/java/dev/evolve/data/esphome/Endpoint.kt)

## Composite-image boot-path diagnosis

**Phase 6a - Extend input coverage after lamp-function acceptance.**

A separately labeled synthetic 2 MiB image can extend the diagnosis beyond app-only execution. It combines a verified public donor with the decrypted reference application. The reconstructed own-device image is also reserved for a separately labeled diagnostic run at this stage; neither input is accepted by the current app-only `start.sh`.

Implement a separate, explicitly named composite input mode for this diagnosis. Do not relax the current `app_image` size and format checks or silently relabel a full backup as an app container.

| Step | Required behavior | Acceptance evidence |
| --- | --- | --- |
| Donor verification | Extract the public 2 MiB donor from `firmware/recovery/` and verify the raw dump byte-for-byte against the [documented SHA-256](../firmware/recovery/SHA256SUMS) before copying. | The verified hash is recorded in the ignored portable runtime. |
| App insertion | At offset `0x011000` in the Tuya default layout, replace only the app partition with the decrypted reference UF2 application. Apply Beken CRC16 striping exactly as ltchiptool does on hardware. Keep bootloader, OTA/download, calibration and storage regions as donor bytes. | The inserted app matches the reference byte-for-byte and every other region remains unchanged. |
| Boot-path run | Execute the composite in a bounded, isolated run. | UART shows bootloader RBL/header and CRC validation followed by application start, without emulator error or reset-counter entry. |

Simple concatenation, a renamed UF2 or assumed padding is not a composite. The result is a synthetic diagnostic input, not a physical-device dump, and does not establish device-specific calibration, MAC, radio behavior or OTA writes. Writing the OTA/download partition requires a separate bounded test with its own acceptance criteria.

The composite contains the private reference application. Keep it and its logs in ignored `scripts/emulator/emulator-tmp/`, never in tracked files.

## Pre-OTA emulator gate

**Phase 6b - Validate the exact UF2 intended for transfer.**

> [!IMPORTANT]
> This gate is not implemented. The roadmap currently authorizes no OTA transfer.

The gate follows the OTA incident on 2026-12-27, which left the lamp unbootable. UART recovery restored the application, and the remaining OTA data did not establish the cause.

Every UF2 application image intended for transfer to the projector must pass the applicable gate using the exact bytes that will be written.

| Gate | Required behavior | Acceptance evidence |
| --- | --- | --- |
| Exact-byte minimum | Validate BK7231N UF2 metadata and flash address ranges, record the file hash, and execute the exact UF2 in a bounded, isolated emulator run. | No fatal emulator error, reset loop or reset-counter entry. Hash and run limits are recorded in the ignored portable runtime. |
| Exact-byte full | After lamp-function acceptance, additionally publish the API through an explicitly approved host or LAN path and query it with a real `aioesphomeapi` client. | `connect()` and `device_info_and_list_entities()` return compatible device info and a non-empty entity list for the exact image. |

Current scripts accept only a fixed-size encoded app container and reject UF2 input. They do not validate UF2 metadata or flash ranges and do not execute the exact UF2 bytes. A UF2-to-app-container conversion may support a separately labeled app-only diagnosis only when its byte relationship to the UF2 is proven. It is not exact UF2 execution or OTA approval.

Once the required gate exists, transfer only an image that passed it. A failed gate is a finding about the image, not proof of a firmware defect. The gate does not replace the image checks in the [OTA guide](ota.md) or establish radio behavior.

## YAML comparison acceptance

**Phase 6c - Attribute differences only after the reference acceptance works.**

1. Freeze the emulator build, reference input, network, client, command sequence and runtime limits.
2. Run the unchanged reference and a minimal, separately named YAML variant under identical conditions with the same test script.
3. Compare device info, entities, states and before/after GPIO/PWM traces. Attribute only reproducible differences to YAML.
4. Require separate explicit hardware authorization, backup and flash/readback verification before any physical transfer.

---

## Reference evidence

This hardware evidence constrains the emulator phases. It is not a set of additional emulator phases.

### Own-device full dump

The existing 2 MiB own-device image is **reconstructed**. A direct verified sector-0/full-range read and physical restoration remain unproven. [Acquisition and verification](bootloader-reconstruction.md) · [UART backup procedures](flash.md#uart-backup-procedures)

| Acceptance check | Result |
| --- | --- |
| Account for every flash range | The first 510 bytes came from a matching reference. All remaining bytes came from the projector. The complete bootloader matched the verified recovery donor. |
| Verify the image and preserve provenance | Bootloader frame and RBL checks passed. The private archive was unpacked and verified and includes the image, provenance and region hashes. |
| Identify the installed application | Private build records and readback establish that both regions written by the recovery UF2 matched the installed bytes. The archived reference YAML names the entity `Star Button` and configures GPIO14 with `INPUT_PULLDOWN_16` and `inverted: false`; the temporary active-low template edit on 2026-12-27 was reverted. |
| Identify the failed OTA image | The download area starts with 4 KiB of erased bytes. No complete failed image could be identified in the remaining data. |

The absence of an identifiable complete OTA image is a negative search result; it does not establish which firmware ran before recovery.

After lamp-function acceptance, use the identified input only for the labeled [boot-path checks](#composite-image-boot-path-diagnosis). Physical restoration, OTA acceptance and button operation remain separate checks. Keep device images, logs and identifiers out of tracked files; repo-internal copies belong in ignored `scripts/emulator/emulator-tmp/`.

### Cable-button evidence base

External same-model reports collected on 2026-12-27 provide a firmware hypothesis, not validation of this project's cable or PCB. Dawk323 reported the cable button working on GPIO14 under OpenBeken and ESPHome; the OpenBeken entry uses `"14": "Btn;5"`. helge1 confirmed the shared ESPHome configuration as working.

- [Elektroda build thread](https://www.elektroda.com/rtvforum/topic3984240.html)
- [OpenBeken device database](https://github.com/OpenBekenIOT/webapp/commit/6e8ab382203a3cbe449f829a518a8ab31ac0e7af)

The working reference configures GPIO14 as `INPUT_PULLDOWN_16` with `inverted: false`, implying an idle-LOW line that reads HIGH while pressed. A virtual LOW-to-HIGH transition models that firmware input; HIGH-to-LOW does not match the reference. The pin remains unvalidated on this device.

A simulated press does not establish the physical USB-C power or signal path and does not change the lamp-function exclusion. Verify the entity and its behavior, then check the cable, receptacle, GPIO14 signal path and hardware variant separately. Configuration alone is not physical proof. See [USB-C power-cable button](wiring.md#usb-c-power-cable-button-important) and [firmware pin assignments](wiring.md#firmware-pin-assignments).

The cable-button assembly also contains an LED. A thread report says the stock firmware drove it and that it stopped working after third-party flashing. GPIO15 (`P15`, module pin 21) is an unverified candidate for its drive line; the [Tuya CBU datasheet](https://developer.tuya.com/en/docs/iot/cbu-module-datasheet?id=Ka07pykl5dk4u) documents P15 only as a common GPIO reusable as SPI_CS. A stock-application composite or own-device run may show which GPIOs the firmware configures, but that is not physical LED validation.
