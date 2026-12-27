# Emulator roadmap

## Goal

The emulator shall operate as a **script-controlled virtual BlissLights Evolve lamp**. It shall execute the **unchanged application bytes from the verified private reference UF2**, expose the real ESPHome API, and provide measurable virtual GPIO/PWM states for fog, laser, and motor control. A local rebuild, synthetic API server, boot banner, DHCP lease, or live PID does not satisfy this goal.

## Lamp service interface

The helper shall expose:

```bash
emulator-lamp start --input <approved-private-reference-input> --runtime <private-runtime>
emulator-lamp publish --mode loopback
emulator-lamp status
emulator-lamp stop
```

The reference input shall resolve byte-for-byte to the application in the verified private Evolve UF2. A UF2 shall not be renamed to BIN, replaced by a rebuild, or completed with assumed flash contents.

| Command | Required behavior | Acceptance evidence |
| --- | --- | --- |
| `start` | Verify the reference input; create a private runtime; start a bounded emulator and isolated network; record PID/log and cleanup traps. | Reference identity and limits are recorded in the private runtime, and the emulator starts within those limits. |
| `publish` | Publish API TCP port `6053` only through an explicitly approved path. The loopback test mode is `127.0.0.1:16053` to emulated `6053`, with client and emulator in the same `bwrap --unshare-net` namespace. | A real client connects through the published address. |
| `status` | Query a real `aioesphomeapi` client; a PID or open socket alone is insufficient. | `connect()` and `device_info_and_list_entities()` return device info and a non-empty entity list. |
| `stop` | Terminate the recorded process and remove forwarding, publication, and temporary runtime resources; clean up on errors/signals and be idempotent. | Process, API port/forwarder, any mDNS advertisement, and temporary runtime resources are verifiably gone. |

TCP reachability and mDNS discovery are separate checks. mDNS support in BekenEmulator is unproven; a host-side responder, LAN publication, `--net-out`, cloud access, or FRITZ!Box access requires separate explicit network approval.

Lifecycle acceptance requires `start → publish → status` to expose device info and entities through a real client, followed by `stop` with verified removal of the process, API port/forwarder, publication, and temporary runtime resources.

## Lamp-function acceptance

The virtual lamp passes only when all of the following are measured with the unchanged reference:

- A bounded run continues without a reset loop or emulator run error.
- `connect()`, `device_info_and_list_entities()`, and `subscribe_states()` return device info, a non-empty entity list, and at least one real state update.
- Separate fog, laser, and motor commands through the real API each produce a documented, reproducible before/after virtual GPIO/PWM measurement.
- The USB-C cable button is excluded until its actual power/signal path is established; a GPIO14 simulation alone is insufficient.

App-only boot, association/DHCP, GPIO initialization, or a live process is not lamp functionality.

## YAML comparison acceptance

YAML variants are evaluated only after lamp-function acceptance.

1. Freeze the emulator build, reference input, network, client, command sequence, and runtime limits.
2. Run the unchanged reference and a minimal, separately named YAML variant under identical conditions with the same test script.
3. Compare device info, entities, states, and before/after GPIO/PWM traces. Attribute only reproducible differences to YAML.
4. Require separate explicit hardware authorization, backup, and flash/readback verification before any physical transfer.

## Technical limits

An app-only input is not a complete 2 MiB flash dump and does not establish bootloader/OTA behavior. Emulator results do not establish radio performance, electrical stability, physical laser output, motor movement, or hardware release.

Technical background: [Emulator-assisted firmware diagnosis](emulator.md).
