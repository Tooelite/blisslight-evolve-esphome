# Emulator roadmap

Roadmap for the **BlissLights Evolve SKY-EVOLVE-B-RCWB** with a **Tuya CBU / BK7231N** module. Each phase has its own acceptance evidence; completing a later phase does not satisfy an earlier one.

[Target](#target) · [Status](#status-and-next-action) · [Lamp acceptance](#lamp-function-acceptance) · [Pre-OTA gate](#pre-ota-emulator-gate) · [Reference evidence](#reference-evidence)

## Target

Run the unchanged application bytes from the verified private reference in BekenEmulator and expose the behavior of a real Evolve lamp within the capabilities the emulator can represent:

- Real encrypted ESPHome API with device info, entities and state updates.
- Reproducible virtual GPIO/PWM measurements for every covered fog, laser and motor channel.
- Argument-free `start`, `publish`, `status` and `stop` commands with verified cleanup.

A local rebuild, synthetic API server, boot banner, DHCP lease or live PID does not meet this target. Physical actuator behavior needs separate hardware acceptance under its own explicitly authorized criteria.

## Status and next action

| Workstream | Status | Next proof |
| --- | --- | --- |
| Setup and lifecycle | Pinned build, strict local YAML, isolated argument-free start/stop and eleven focused tests are implemented. | Keep this behavior while adding network resources and cleanup. |
| App-only startup | Loader, CRC/RBL checks and 0/5/15-second alive checks pass. Long-duration stability and approved input identity remain open. | Use the validated input for the phase 3 real-client test. |
| Own-device image | The 2 MiB image is reconstructed and verified offline. Direct sector-0/full-range acquisition and physical restoration remain unproven. [Evidence](#own-device-full-dump) | Keep the reconstructed label; use it only for the labeled phase 6a diagnosis after phase 4. |
| Wi-Fi and ESPHome API | Default start uses `--unshare-net`. The optional `network` config section wires the virtual peer and a loopback `6053:6053` forward in host mode; `publish.sh` and `status.sh` do not exist and no real client exchange is established. A placeholder smoke run (no real credentials) confirmed loader validation, app boot, peer attach with role negotiation and the active forward; association/DHCP is pending the image's credentials in the local config. | Enter the image's SSID/passphrase in the local `config.yaml`, start, and read association plus DHCP offer/ACK from `emulator.log` (phase 1), then complete phases 2 to 3. |
| Lamp functions | GPIO/PWM initialization was observed. No command-driven before/after measurements exist. | Complete phase 4 for every covered channel. |
| LAN and Android | `lan` mode with a tracked LAN proxy on the configured address and the `mdns_enabled` responder on UDP `5353` are implemented. No Android runtime test exists yet. | Complete the phase 5 Android runs only after the host API works and with separate approval. |
| Bootloader, OTA and YAML | App-only input cannot validate these areas. Composite boot, exact-byte UF2 gate and YAML comparison are not implemented. | Schedule phases 6a, 6c and the full 6b gate after phase 4; the minimum 6b gate is required before any OTA. |
| Long-duration stability | Only short bounded smokes exist. Long-run instruction accounting and sustained RTOS/ESPHome behavior remain unproven. | After phase 4, run a bounded long-duration test and record duration, instructions, resets/errors and cleanup. |
| Radio and physical hardware | Real radio performance and physical behavior are not established by the emulator smoke. | Keep radio and hardware validation separate. |
| USB-C button YAML | The `star_button` entity ("Star Button", `binary_sensor` GPIO14, `INPUT_PULLDOWN_16`, `inverted: false`) is the current firmware hypothesis; the temporary active-low edit of 2026-12-27 was reverted. The button is non-functional on the lamp as of 2026-12-28. | Run the [USB-C button investigation plan](#usb-c-button-findings-log-and-investigation-plan-2026-12-28). |

Implemented commands:

```bash
scripts/emulator/setup.sh
scripts/emulator/start.sh
scripts/emulator/stop.sh
```

Set `app_image` in the ignored `scripts/emulator/config.yaml` before start. The [setup guide](emulator-setup.md) defines input and keys; [verification status](emulator.md#verification-status) records evidence and limits.

**Next action:** phase 1, the required virtual Wi-Fi peer. A host-only publication path and any host/LAN network-namespace sharing require explicit approval before use. No LAN publication, firewall change or router access is authorized here.

**Dependencies:**

- Phases 1 to 3 are sequential. Phases 4 and 5 branch from phase 3; phase 5 also needs separate approval.
- Phases 6a, 6c and the full 6b gate follow phase 4. The minimum 6b gate is independently required before any OTA.
- Phases 6a to 6c are separate work packages, not a mandatory sequence.

## Wi-Fi peer and network config

**Phase 1 - establish the network foundation.**

The application needs a virtual Wi-Fi peer before its API can work. A legacy diagnostic reached association and DHCP under an explicit timer-v2 assumption and without a forced MAC write. The optional `network` section now attaches the peer at startup; reproduce that result through the current scripts.

1. Identify the peer settings required by the actual image and the pinned emulator: the virtual peer must offer the same SSID and WPA2 passphrase that are baked into the image, because the guest never uses the host's real WLAN. Keep SSID, passphrase and API key private.
2. Network config validation and command-specific preflight are implemented in the runner.
3. Wi-Fi peers and the port forward attach at emulator startup. Without a `network` section, keep the `--unshare-net` behavior.
4. Reproduce association and DHCP through the current scripts. Treat this as network setup evidence, not proof of real radio, Wi-Fi CCMP or the ESPHome API.

Config additions for phases 1 to 3:

```yaml
network:
  mode: host
  host_address: 127.0.0.1
  port: 6053
  wifi_role: auto
  wifi_ssid: null
  wifi_passphrase: null
  mdns_enabled: false
  mdns_instance: blisslight-evolve
# api_encryption_key: null   # planned for phase 3
```

The `network` section is implemented, including `lan` mode with a tracked LAN proxy and the `mdns_enabled` responder; see the [setup guide](emulator-setup.md#optional-network-section) for the exact keys and warnings. Only `api_encryption_key` remains planned.

| Key | Meaning |
| --- | --- |
| `network.mode` | `host` for the first approved host-only proof; `lan` only after separate approval and the phase 5 proxy. |
| `network.host_address` | Loopback for host mode; an explicitly approved non-loopback address for LAN. |
| `network.port` | TCP `6053` on both the emulated lamp and its host publication. |
| `network.wifi_role`, `network.wifi_ssid`, `network.wifi_passphrase` | Private virtual-peer settings required by the actual image. `null` means unconfigured, not a public credential. |
| `api_encryption_key` | Planned for phase 3: private key for the real ESPHome client; `null` until configured. |
| `network.mdns_enabled`, `network.mdns_instance` | Implemented for phase 5: host-side mDNS responder advertising `_esphomelib._tcp.local` with the approved LAN address and port `6053`. |

Review the upstream CLI process-argument exposure before a credentialed run. Never log the API key or Wi-Fi passphrase.

**Phase acceptance:** the extended scripts establish the required virtual peer and clean it up reliably. A packet log or DHCP lease alone does not complete the later API phases.

## Host API publication

**Phase 2 - publish the lamp on its own API port.**

- The API uses TCP port `6053` on both the emulated lamp and the host publication: `6053:6053`.
- With a `network` section, start publishes `6053:6053` on the configured host loopback address through the emulator's own `--net-forward`. If the port is unavailable, start fails before launch. An alternate host port requires explicit configuration and a non-standard label; it is never a silent fallback.
- Implement argument-free `publish.sh` that reads the ignored local config for a separately managed publication.
- Host mode is the first proof path through `127.0.0.1:6053` and requires an explicitly approved host-only path.
- Upstream peers and forwards attach at startup, so `publish.sh` must not reconfigure or restart a running emulator.

**Phase acceptance:** a real client connects through the configured host address and TCP port `6053`. TCP reachability alone is insufficient; phase 3 must prove the protocol exchange.

## Real-client status

**Phase 3 - prove the ESPHome API with a real client.**

Planned command interface:

```bash
scripts/emulator/start.sh
scripts/emulator/publish.sh
scripts/emulator/status.sh
scripts/emulator/stop.sh
```

All four commands are argument-free and read settings from the ignored local config. `publish.sh` and `status.sh` are planned, not implemented.

| Command | Acceptance evidence |
| --- | --- |
| `start` | Validated reference input and loader checks, optional SHA-256 pin, read-only source bind, configured network mode under GNU `timeout`, and runtime records needed by stop. An unpinned start is labeled and does not prove approved identity. |
| `publish` | Required virtual peer plus TCP `6053` published through the configured path; a real client connects. TCP reachability alone is insufficient. |
| `status` | Real `aioesphomeapi` client with the private key from `config.yaml`; `connect()` and `device_info_and_list_entities()` return compatible device info and a non-empty entity list. A PID or open socket is insufficient. |
| `stop` | Idempotent cleanup on success, errors and signals. Emulator, forwarder, API port, any mDNS advertisement and runtime are gone; build and source images remain. |

Lifecycle acceptance is `start -> publish -> status -> stop` with real device info and entities, followed by verified resource removal. A supervisor-free start alone is lifecycle evidence only; it does not satisfy API or lamp-function acceptance.

### Isolation and resource cleanup

- Host and LAN modes share the host network namespace and reduce isolation. This sharing requires explicit approval for either mode.
- The upstream forward may bind only host loopback. A separately managed LAN proxy may bind the approved LAN address in phase 5.
- Track and clean up the emulator, proxy and mDNS processes independently. When later phases add evidence files, update the recognized runtime manifest and stop cleanup in the same change. Unknown runtime files are never silently deleted.
- `--net-out`, cloud access and router administration are outside this plan.
- Pin real-client and optional mDNS dependencies in an ignored virtual environment under `emulator-tmp/`, not globally. Package download or installation requires separate approval.

## Lamp-function acceptance

**Phase 4 - measure every capability the emulator actually virtualizes.**

Freeze a coverage matrix before the acceptance run. Include the API and every fog, laser and motor GPIO/PWM channel with its command, pin or signal and expected before/after measurement.

| Classification | Meaning | Effect on acceptance |
| --- | --- | --- |
| `covered` | The emulator implements the capability and can measure it at the defined interface. | Every covered test must pass with the unchanged reference and its frozen expected result. |
| `not virtualized` | The emulator cannot represent or measure the capability or physical property. | Document the reason and affected property. It is neither a failed test nor a blocker. |

A failed `covered` test may not be reclassified afterwards to obtain a pass. When every `covered` test passes, emulator acceptance passes within this declared scope. `not virtualized` entries do not prevent that pass. Separate hardware acceptance uses its own explicitly authorized criteria and does not change the emulator result.

Required evidence:

1. A bounded run continues without a reset loop or emulator run error.
2. Real `connect()`, `device_info_and_list_entities()` and `subscribe_states()` return compatible device info, a non-empty entity list and at least one real state update.
3. For every covered fog, laser or motor channel, a separate real-API command produces a documented, reproducible before/after virtual GPIO/PWM measurement.
4. Every non-virtualized property has a documented reason and affected behavior.

A log line, GPIO initialization or live PID alone is insufficient. GPIO-only evidence satisfies the covered control-signal criterion, not physical actuator behavior.

### Physical limits

The emulator has no physical nebula, motor or laser. Motor movement, laser optical output or power, electrical load behavior and hardware safety remain hardware tests. Physical USB-C cable-button behavior is outside emulator scope until its actual power/signal path is established; a GPIO14 simulation is not a hard abort criterion.

## LAN and Android acceptance

**Phase 5 - test the approved client paths after the host API works.**

- Set `network.mode: lan` only after separate explicit approval, with a configured non-loopback host LAN address and a correspondingly scoped firewall rule. Start then launches a tracked `lan-proxy` helper that binds the LAN address and forwards to the emulator's loopback `--net-forward 6053:6053`; `stop.sh` terminates it with the emulator.
- Manual Android connection uses the approved host address, TCP port `6053` and `api.encryption.key` from the matching private firmware YAML, mapped to `api_encryption_key` in the emulator config.
- The Android app guide documents `6053` as its default port. The key must be 32 bytes and non-zero. The app requires encrypted ESPHome Native API version 1.20 or newer, and the reported device identity must be confirmed.
- Endpoint validation accepts ports `1..65535`, but the project contract remains TCP `6053`. These are source findings, not an Android runtime test.
- For the separate "Find lamp" test, set `network.mdns_enabled: true`. The tracked host-side mDNS responder uses UDP port `5353` (shared via SO_REUSEADDR, answering multicast queries) and advertises `_esphomelib._tcp.local` with the approved non-loopback host address and TCP port `6053`. Android `NsdManager` resolves that service and rejects loopback addresses. The emulator runs the unchanged app image and does not re-implement its discovery; if the image itself advertises no mDNS, the host responder is the only advertisement.
- LAN publication, the host proxy, firewall changes, mDNS and any router access each require explicit approval. Manual connection and mDNS discovery are separate acceptance checks. A separate router client with its own IP/MAC is not required.

Android source references:

- [App guide](https://github.com/Tooelite/blisslight-evolve-esphome-android/blob/3380815e34a02d20f4ba8de080c21267bfbee408/README.md)
- [Discovery implementation](https://github.com/Tooelite/blisslight-evolve-esphome-android/blob/3380815e34a02d20f4ba8de080c21267bfbee408/app/src/main/java/dev/evolve/data/esphome/EspHomeDiscovery.kt)
- [Endpoint validation](https://github.com/Tooelite/blisslight-evolve-esphome-android/blob/3380815e34a02d20f4ba8de080c21267bfbee408/app/src/main/java/dev/evolve/data/esphome/Endpoint.kt)

## Composite-image boot-path diagnosis

**Phase 6a - extend input coverage after lamp-function acceptance.**

Use a separately labeled synthetic 2 MiB image to diagnose beyond app-only execution. It combines a verified public donor with the decrypted reference application. The reconstructed own-device image is also reserved for a separately labeled run at this stage. Neither input is accepted by the current app-only `start.sh`.

Implement a separate, explicitly named composite input mode. Do not relax the current `app_image` size and format checks or relabel a full backup as an app container.

| Step | Required behavior | Acceptance evidence |
| --- | --- | --- |
| Donor verification | Extract the public 2 MiB donor from `firmware/recovery/` and verify the raw dump byte-for-byte against the [documented SHA-256](../../firmware/recovery/SHA256SUMS) before copying. | Verified hash recorded in the ignored portable runtime. |
| App insertion | At offset `0x011000` in the Tuya default layout, replace only the app partition with the decrypted reference UF2 application. Apply Beken CRC16 striping exactly as ltchiptool does on hardware. Keep bootloader, OTA/download, calibration and storage regions as donor bytes. | Inserted app matches the reference byte-for-byte; every other region is unchanged. |
| Boot-path run | Execute the composite in a bounded, isolated run. | UART shows bootloader RBL/header and CRC validation followed by application start, without emulator error or reset-counter entry. |

Simple concatenation, a renamed UF2 or assumed padding is not a composite. The result is a synthetic diagnostic input, not a physical-device dump. It does not establish device-specific calibration, MAC, radio behavior or OTA writes. Writing the OTA/download partition requires a separate bounded test with its own acceptance criteria.

The composite contains the private reference application. Keep it and its logs in ignored `scripts/emulator/emulator-tmp/`, never in tracked files.

## Pre-OTA emulator gate

**Phase 6b - validate the exact UF2 intended for transfer.**

> [!IMPORTANT]
> This gate is not implemented. No OTA transfer is currently authorized by this roadmap.

An OTA update on 2026-12-27 left the lamp unbootable. UART recovery restored the application; the remaining OTA data did not establish the cause.

Every UF2 application image intended for transfer must pass the applicable gate using the exact bytes that will be written.

| Gate | Required behavior | Acceptance evidence |
| --- | --- | --- |
| Exact-byte minimum | Validate BK7231N UF2 metadata and flash address ranges, record the file hash, and execute the exact UF2 in a bounded, isolated emulator run. | No fatal emulator error, reset loop or reset-counter entry. Hash and run limits recorded in the ignored portable runtime. |
| Exact-byte full | After lamp-function acceptance, publish the API through an explicitly approved host or LAN path and query it with a real `aioesphomeapi` client. | `connect()` and `device_info_and_list_entities()` return compatible device info and a non-empty entity list for the exact image. |

Current scripts accept only a fixed-size encoded app container and reject UF2 input. They do not validate UF2 metadata or flash ranges and do not execute the exact UF2 bytes. A UF2-to-app-container conversion may support a separately labeled app-only diagnosis only when its byte relationship to the UF2 is proven. It is not exact UF2 execution or OTA approval.

Once the gate exists, transfer only an image that passed it. A failed gate is a finding about the image, not proof of a firmware defect. The gate does not replace the checks in the [OTA guide](ota.md) or establish radio behavior.

## YAML comparison acceptance

**Phase 6c - attribute differences only after reference acceptance works.**

1. Freeze the emulator build, reference input, network, client, command sequence and runtime limits.
2. Run the unchanged reference and a minimal, separately named YAML variant under identical conditions with the same test script.
3. Compare device info, entities, states and before/after GPIO/PWM traces. Attribute only reproducible differences to YAML.
4. Require separate explicit hardware authorization, backup and flash/readback verification before any physical transfer.

---

## Reference evidence

Hardware evidence that constrains the phases above.

### Own-device full dump

The existing 2 MiB own-device image is **reconstructed**. Direct verified sector-0/full-range read and physical restoration remain unproven. [Acquisition and verification](bootloader-reconstruction.md) · [UART backup procedures](flash.md#uart-backup-procedures)

| Acceptance check | Result |
| --- | --- |
| Account for every flash range | The first 510 bytes came from a matching reference. All remaining bytes came from the projector. The complete bootloader matched the verified recovery donor. |
| Verify the image and preserve provenance | Bootloader frame and RBL checks passed. The private archive was unpacked and verified and includes the image, provenance and region hashes. |
| Identify the installed application | Private build records and readback establish that both regions written by the recovery UF2 matched the installed bytes. The archived reference YAML names the entity `Star Button` and configures GPIO14 with `INPUT_PULLDOWN_16` and `inverted: false`; the temporary active-low template edit on 2026-12-27 was reverted. |
| Identify the failed OTA image | The download area starts with 4 KiB of erased bytes. No complete failed image could be identified in the remaining data. |

The missing complete OTA image is a negative search result; it does not establish which firmware ran before recovery.

After lamp-function acceptance, use the identified input only for the labeled [boot-path checks](#composite-image-boot-path-diagnosis). Physical restoration, OTA acceptance and button operation remain separate checks. Keep device images, logs and identifiers out of tracked files; repo-internal copies belong in ignored `scripts/emulator/emulator-tmp/`.

### Cable-button evidence base

External same-model reports collected on 2026-12-27 describe the cable button working on GPIO14 under OpenBeken and ESPHome. They are a firmware hypothesis, not validation of this project's cable or PCB.

- [Elektroda build thread](https://www.elektroda.com/rtvforum/topic3984240.html)
- [OpenBeken device database](https://github.com/OpenBekenIOT/webapp/commit/6e8ab382203a3cbe449f829a518a8ab31ac0e7af)

- Unprovenanced web find (2026-12-28, no source URL): a same-model ESPHome configuration found on the web configures the cable button as a `binary_sensor` on `P14` with `INPUT_PULLUP` and `inverted: true`, using a simple `on_press` toggle instead of `on_multi_click`. Only the button block is recorded here. This polarity contradicts the working reference below and matches the reverted 2026-12-27 template edit (`INPUT_PULLUP`, `inverted: true`), which never ran on the projector. The finder additionally reports the remaining (PWM) part of that configuration as already working on the lamp; that is an unverified user statement, not a project measurement. Without provenance the find carries no evidential weight of its own: it is an open hypothesis for step 3 of the [USB-C button YAML validation](#usb-c-button-yaml-validation-open-todo) todo and must not drive pin, pull-up or pull-down changes.

The working reference configures GPIO14 as `INPUT_PULLDOWN_16` with `inverted: false`: the line idles LOW and reads HIGH while pressed. A virtual LOW-to-HIGH transition models that firmware input; HIGH-to-LOW does not match the reference. The pin remains unvalidated on this device.

A simulated press does not establish the physical USB-C power or signal path and does not change the lamp-function exclusion. Verify the entity and its behavior, then check the cable, receptacle, GPIO14 signal path and hardware variant separately. See [USB-C power-cable button](wiring.md#usb-c-power-cable-button-important) and [firmware pin assignments](wiring.md#firmware-pin-assignments).

The cable-button assembly also contains an LED. GPIO15 (`P15`, module pin 21) is an unverified candidate for its drive line; the [Tuya CBU datasheet](https://developer.tuya.com/en/docs/iot/cbu-module-datasheet?id=Ka07pykl5dk4u) documents P15 only as a common GPIO reusable as SPI_CS. Observing configured GPIOs in a stock-application run would not validate the physical LED.

## USB-C button YAML validation (open todo)

Scope: the USB-C power-cable button only. The physical cable path is unmeasured; this todo validates the firmware/YAML side, not the cable.

1. **Check the lamp image for faulty button YAML.** Compare the button block of the flashed image against the archived reference YAML and the repo YAML (`firmware/esphome/galaxy-evolve-v0.3-dev.yaml`: `binary_sensor` `star_button`, `pin.number: GPIO14`, `mode: INPUT_PULLDOWN_16`, `inverted: false`, plus the `on_multi_click` timings). Confirm that no active-low/`inverted` leftover from the reverted 2026-12-27 template edit is present in the image, and that entity name, pin, mode and timings are internally consistent. Use the phase 6c YAML-comparison procedure for the image-side comparison.
2. **Derive the correct YAML syntax from the CBU documentation.** Cross-check the pin choice and mode against the [Tuya CBU module datasheet](https://developer.tuya.com/en/docs/iot/cbu-module-datasheet?id=Ka07pykl5dk4u) (module pinout: which module pin is GPIO14, what P15 is documented as) instead of assuming the mapping. The correct `pin`/`mode`/`inverted` combination must come from the CBU documentation plus the reference YAML, not from forum shorthand.
3. **Plausibilize the Elektroda/OpenBeken findings and the unprovenanced web find.** Assess whether the same-model reports (cable button on GPIO14 under OpenBeken and ESPHome, links above, plus the unprovenanced active-low web find) are internally consistent and error-free, and whether they apply to this project's cable, receptacle and PCB variant. Until steps 1 and 2 confirm them, they remain an unverified hypothesis and must not drive pin or pull-up/pull-down changes.

No YAML, pin or pull-up/pull-down change may be made from emulator results or forum findings alone; see [USB-C power-cable button](wiring.md#usb-c-power-cable-button-important).

## USB-C button: findings log and investigation plan (2026-12-28)

Target question: why is the cable button non-functional under ESPHome on this lamp right now, and what is the verified correct configuration?

### Findings log

- **F1 - Three external polarity variants on GPIO14 exist and are mutually inconsistent:** the working reference (`INPUT_PULLDOWN_16`, `inverted: false`, line idles LOW, reads HIGH while pressed), an unprovenanced web find (`INPUT_PULLUP`, `inverted: true`; its PWM pins match the M4GNV5 SK20/WB3S config, so it is likely SK20-derived, not same-model Evolve), and the M4GNV5 SK20 WB3S config (`INPUT_PULLDOWN_16`, `inverted: true`). None is validated on this device.
- **F2 - CBU datasheet ([pin definition](https://developer.tuya.com/en/docs/iot/cbu-module-datasheet?id=Ka07pykl5dk4u)):** P14 = module pin 1 = IC pin 11, common GPIO reusable as SPI_SCK. P15 = module pin 21 = IC pin 13, common GPIO reusable as SPI_CS. This confirms GPIO14 is a valid, pinned-out pin; it says nothing about what it is connected to on the projector PCB.
- **F3 - ESPHome on BK72xx/LibreTiny ([GPIO binary sensor](https://esphome.io/components/binary_sensor/gpio/)):** `use_interrupt` defaults to `false` (polling) on LibreTiny platforms, and pull resistors must be set explicitly via the pin mode; without an explicit pull the input floats. The current YAML sets the pull explicitly, so a floating input is not the explanation, but the mode choice remains unverified.
- **F4 - LibreTiny/Beken docs ([BK72xx platform](https://docs.libretiny.eu/docs/platform/beken-72xx/), [CBU board](https://docs.libretiny.eu/boards/cbu/)):** BK7231N has internal pull resistors (`INPUT_PULLDOWN` etc.); `INPUT_PULLDOWN_16` is a LibreTiny-specific variant whose exact resistor value is not publicly documented. BK7231N has a ROM download mode (no hard-brick risk on recovery).
- **F5 - USB-C side:** the CC line only detects attach/orientation ([example explanation](https://www.vitalconngroup.com/blog/usb-c-pinout-explained-what-do-cc1-and-cc2-pins-do)); a button inside the cable must switch some line (VBUS, CC, D+/D-, SBU or GND). Which line, and where it lands on the PCB, can only be determined by measuring the cable and tracing the board.
- **F6 - Current symptom:** the cable button is non-functional on the lamp as of 2026-12-28 ([commit 2fe1bfa](https://github.com/Tooelite/blisslight-evolve-esphome/commit/2fe1bfa1b8dfcc7ae79de6e9629de3cdf4c3e8d4)); the reverted 2026-12-27 active-low edit never ran on the projector and does not explain the symptom.
- **F9 - ESPHome source check (esphome/esphome, dev branch, 2026-12-29):** ESPHome has no special "USB-C cable button" mechanism; a button only works as a plain GPIO level change (button to GND with `INPUT_PULLUP` + `inverted: true`, or to 3.3 V with `INPUT_PULLDOWN` + `inverted: false` - the reference polarity). On bk72xx, `use_interrupt` defaults to `false` (`esphome/components/gpio/binary_sensor/__init__.py`), so the pin is sampled in `loop()` on every main-loop iteration (`gpio_binary_sensor.cpp`) - not on a slow interval - and short presses are caught as long as they outlast one loop iteration; `on_multi_click` works from the published state changes. If the cable button switches VBUS/CC/PD instead of a GPIO, no firmware can see it; only a PD controller chip (ESPHome `fusb302b`, I2C, ESP32-class hosts) could observe that, and whether the projector PCB has one is a phase B question. USB host/tinyusb components do not exist for bk72xx.
- **F8 - YAML is compile-time only (to verify against the flashed image):** any button-config change (pin, mode, `inverted`, entities) requires a rebuilt ESPHome image flashed over UART; the running firmware never changes from YAML alone. OTA is not available until the 6b gate exists (2026-12-27 OTA bricked the lamp). Open question: whether the currently flashed image matches the repo YAML button block is unverified - the phase 6c image-vs-YAML comparison is pending and needs the laptop. To verify: run the phase 6c comparison, and for any YAML change build a new image via the build pipeline and flash it over UART with backup and readback (phase E authorization required).
- **F7 - Causes not yet excluded:** (a) the button does not reach a GPIO at all (cable may switch power or a CC/PD line instead of a CBU input); (b) wrong polarity/mode for this unit; (c) the flashed image contains a wrong button block (not yet compared, todo step 1); (d) pin conflict (GPIO14 is reusable as SPI_SCK); (e) defective cable, receptacle or button path; (f) app-side entity mismatch (button works on the device but is not surfaced in the app).

### Investigation plan (battle plan)

| Phase | Action | Result needed | Authorization |
| --- | --- | --- | --- |
| A - Cable measurement | Continuity of every USB-C pin (VBUS, GND, CC1/CC2, D+/D-, SBU, VCONN) with the button pressed and released, cable alone, against a reference USB-C pinout | The exact line(s) the button switches and their logic | Hardware work on the cable only; separate approval |
| B - PCB trace | With the device open, laser electrically disconnected and original PSU: trace the switched line from the USB-C receptacle to the CBU module pin / IC pin; photograph the path | Whether the line lands on a GPIO (which one), on power, or on a CC/PD controller | Opening the device; separate approval |
| C - Firmware/YAML validation | Existing todo steps 1-3: compare the flashed image's button block against the archived reference YAML and the repo YAML (phase 6c procedure); derive pin/mode from the CBU datasheet plus the reference; classify the external reports (F1) | A verified image-side button block and a doc-derived pin/mode hypothesis | Repo/emulator work, no device write |
| D - Emulation | Model the confirmed transition in the emulator once the real signal path is known (LOW-to-HIGH per the reference if a GPIO input is confirmed) | Emulator evidence that the YAML reacts to the real signal | Emulator only |
| E - Hardware verification | Flash a minimal test build reading the identified pin and watch the state via the API; only after A-C agree | A working button on the lamp | Separate explicit authorization, backup and readback |

**Emulator limit:** the emulator simulates only the CBU chip, never the USB-C power cable. It can validate firmware behavior for an already known signal (phase D), but it can never locate the button signal - only the real lamp with the original cable (phases A/B, and phase E for verification) can show where the button signal is actually measured.

**Gate:** no YAML, pin or pull-up/pull-down change may be made from emulator results or forum findings alone.

### Phase E preparation (proposal, not yet authorized)

Diagnostic build for the real lamp: register every free candidate GPIO as an internal binary_sensor, so Lamp Remote (full raw dump plus button event log) can watch all pins at once while the cable button is pressed.

| Candidate pin | Note |
| --- | --- |
| GPIO14 | current firmware hypothesis (`star_button`) |
| GPIO0, GPIO1 | free (UART2) |
| GPIO16, GPIO17 | free (SPI MOSI/MISO) |
| GPIO20, GPIO21 | free (I2C1 / JTAG TCK/TMS) |
| GPIO22 | free (JTAG TDI) |
| GPIO28 | free |
| GPIO23 (ADC3) | analog input; measure with a multimeter instead of a binary_sensor |

Excluded: GPIO6/7/8/9/24/26 (PWM outputs in use), GPIO15 (status LED), GPIO10/11 (UART1, flashing).

Sketch (one block per candidate pin; verify the exact syntax against the [ESPHome GPIO binary sensor docs](https://esphome.io/components/binary_sensor/gpio/) before use):

```yaml
binary_sensor:
  - platform: gpio
    id: diag_gpio14
    name: Diag GPIO14
    internal: true
    pin:
      number: GPIO14
      mode: INPUT_PULLUP
```

Procedure: back up the current image first (phase 6c procedure), flash the diagnostic build over UART, open Lamp Remote, press and release the cable button, and read off which diag entity changed. Polarity is unknown by design - any transition on any candidate pin is the signal. Requires the explicit authorization of phase E; the emulator cannot substitute for this (see emulator limit above). Note: polling is not the bottleneck - the native API pushes state changes via `subscribe_states`, and Lamp Remote additionally records every transition server-side with a timestamp, so even a press shorter than the UI poll interval is captured. The gap is entity coverage: the running firmware exposes only GPIO14 as a button entity, so a button wired to any other pin produces no state change at all, no matter how often you poll.
 Phases A/B are prerequisites for any hardware conclusion; phase C can proceed in parallel from the image and docs.
