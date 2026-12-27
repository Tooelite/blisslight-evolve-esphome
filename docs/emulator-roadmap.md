# Emulator roadmap

This roadmap tracks measurable proof obligations for project-specific BK7231N emulation. A step is complete only when its acceptance evidence exists; an earlier step does not prove a later one.

## Firmware identity and safety

- Every project-specific run must execute the **same application bytes as the private reference UF2 flashed to the Evolve**. Verify them byte-for-byte before execution. Do not substitute a local rebuild, another projector image, or a synthetic API implementation.
- The current app-only input is not a complete 2 MiB flash dump. Full-boot and OTA tests remain blocked until a complete verified image is available; never fill unknown regions with assumed data.
- Keep runs bounded and network-isolated. Do not access the physical lamp without a separate explicit hardware assignment.
- Keep private firmware, credentials, readbacks, logs, captures, device identifiers, and local paths outside this repository.

## Current support level

App-only startup and initialization diagnosis is established. Association and DHCP offer/ACK were observed only in a legacy virtual-peer run with an explicit timer-v2 diagnostic assumption and without a forced MAC write. Encrypted API communication and command-driven outputs are not established.

## Steps and acceptance criteria

| Step | Acceptance evidence | Current status |
| --- | --- | --- |
| **1. Reference identity and input contract** | Byte-for-byte application match; documented input format and limits; one bounded, isolated run command. | Established for the current app-only input; full-boot input is blocked. |
| **2. Network and encrypted transport** | DHCP/IP reachability, TCP connection, and a real Noise handshake assessed separately over an explicitly approved loopback path. | Not established. Legacy association/DHCP alone is insufficient. |
| **3. ESPHome API readout** | Using `aioesphomeapi`, `connect()`, `device_info_and_list_entities()`, and `subscribe_states()` return device info, a non-empty entity list, and at least one real state update. | Not established; blocked until step 2. |
| **4. Virtual outputs** | Separate fog, laser, and motor commands through the real API, each with before/after virtual GPIO/PWM measurements. | Blocked until step 3. |
| **5. USB-C cable button** | The actual cable power/signal path is established before modeling, followed by an observable input/state change or a documented blocker. | Blocked pending signal-path evidence; a GPIO14 simulation is insufficient. |
| **6. YAML variant validation** | A minimal, separately named diagnostic variant produces a measured emulator result and remains distinct from the unchanged reference. | Blocked until steps 3–5 provide a baseline. No physical flash without new authorization. |
| **7. Review and documentation** | After each measured step, update the support level, limitations, and this roadmap with anonymized acceptance evidence. | Ongoing. |

## Decision gates

- **Wi-Fi CCMP:** legacy association or DHCP does not prove protected data frames. A model change requires a separate focused justification and regression test.
- **Timer model:** a diagnostic timer assumption is not a production correction. A production change requires a focused public regression test and the complete emulator test suite.
- **Full boot and OTA:** require a complete verified flash image; the current app-only run cannot provide this evidence.
- **Physical validation:** emulator results never approve electrical behavior, radio performance, laser output, motor movement, or a firmware release for the physical lamp.

## Maintenance rule

Record only anonymized acceptance evidence, limitations, and the next smallest justified step. Do not add raw logs, private paths, credentials, device identifiers, or session narratives to this roadmap. The cumulative evidence and its limits are summarized in [Emulator-assisted firmware diagnosis](emulator.md).
