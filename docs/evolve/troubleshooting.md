# Operational checks

These checks cover the [BlissLights Evolve](overview.md).

Identify the ESPHome version used for the installed firmware. The build guide documents the reference commit and the checks for using a newer version. For checks after installation, see the flashing guide. [Build instructions](build.md) · [First-boot checks](flash.md#verify-after-first-boot)

For the verified scope and limits of emulator-assisted investigation, see [Emulator-assisted firmware diagnosis](emulator.md). Emulator results do not replace the physical checks in this guide.

## No light or Wi-Fi after power-up

Check the power adapter and cable first. If the projector is missing from the router, look for the `Galaxy-Evolve` fallback network configured in the template. The projector can start with the lights off. An unlit cable indicator alone tells you little about the state of the firmware.

Before powering an open projector, [disconnect the laser](flash.md#disconnect-the-laser). Use the original supply. On [REV1.6](wiring.md#pcb-connections), check `+5V` at the USB-C input and `3V3` at the module against GND during startup. If either supply drops or CEN stays low, check the power and reset circuits before attempting a flash.

With stable power, [identify the chip over UART1](wiring.md#chip-identification-requires-download-mode). This interrupts the application without writing to flash. A response confirms communication with the bootloader. If there is no response, check the port, crossed TX/RX lines, common ground and reset timing. The standard build disables [ESPHome logging](#logging), so UART2 may be silent.

[Back up the full flash](flash.md#back-up-the-complete-flash) before writing. To reinstall ESPHome, use the [verified UF2 for your board](flash.md#check-the-exact-image). Restoring the original firmware first is unnecessary for a normal ESPHome installation.

## Flash read fails at address zero

Check the last line of the [UART backup](flash.md#uart-backup-procedures) output before deciding whether to retry.

| Observation | What to check |
| --- | --- |
| `Unknown bootloader CRC` followed by a successful connection | The tool could not identify the bootloader by its checksum. Check whether the read itself succeeds. This warning alone does not establish a hardware fault. |
| `No response received` before the read starts | Check the [port and connection](flash.md#if-a-step-fails). No sector has been verified yet. |
| CRC mismatch at `0x0` with a 28,672-byte file | Keep the fragment for diagnosis. Check whether a [read starting at sector 1](flash.md#crc-failure-at-address-zero) succeeds. |
| Both the full and partial reads fail | Check the adapter, power, wiring and reset sequence before drawing conclusions about the flash. |
| Only the first sector fails repeatedly | Preserve the partial backup and [compare the app](flash.md#compare-the-two-reads). Record the tool version, address range and error before changing the setup. |

Keep `-c` enabled. With `-C`, two matching hashes show that the files agree, but the reader has skipped device CRC verification. The [Evolve case study](bootloader-reconstruction.md) explains why repeated resets and a working normal boot cannot establish a valid first-sector read.

## Confirm the running firmware

Check that the FRITZ!Box or other router reports the projector as **currently connected**, with an IP address. A saved device entry alone is insufficient. An encrypted ESPHome API device-info response can confirm the firmware version, build time and original hardware MAC independently of the router's cached entry.

## Confirmed Evolve Wi-Fi fix: `wifi.hidden: true`

**Keep `wifi.hidden: true` even if your router broadcasts its SSID.**

```yaml
wifi:
  hidden: true
```

This selects ESPHome's direct SSID connection path without the initial scan-based BSSID/channel selection. On the tested projector, scan-based connections timed out. Connecting directly by SSID worked.

On 16 November 2026, the `v0.3-dev` build passed flash verification, joined Wi-Fi and answered an encrypted API device-info request. See the [reference toolchain](build.md#reference-toolchain) for the exact ESPHome revision and SDK versions.

- Use a 2.4 GHz network.
- Retain the original hardware MAC. No MAC override was required in the confirmed working firmware.
- The final firmware also disables ESPHome logging. Logger shutdown is not a demonstrated Wi-Fi fix and its CPU/power benefit was not measured.
- If several access points share the SSID, this mode skips ESPHome's initial scan-based selection of the strongest access point. [ESPHome Wi-Fi option](https://esphome.io/components/wifi/#connecting-to-multiple-networks)

**Scope of the result:** This is the confirmed configuration fix for the tested Evolve installation. The underlying driver defect was not conclusively isolated. Boot-to-connection time, repeated cold starts, long-term stability, OTA and all projector functions were not separately validated by that Wi-Fi/API test. Do not infer a universal fix for all BK7231N devices or attribute the result to a MAC change or logger shutdown.

## Logging

The standard configuration disables normal ESPHome serial and API logging. The BootROM or SDK may still emit output.

```yaml
logger:
  level: NONE
  boot_log_level: NONE
  baud_rate: 0
```

### Build and read UART logs

1. From the repository root, copy the private configuration. This leaves the regular build settings available for reinstalling later.

   ```bash
   DIAG_CONFIG=firmware/esphome/galaxy-evolve-v0.3-dev.diagnostic.local.yaml
   umask 077
   if [ ! -e "$DIAG_CONFIG" ]; then
     cp -- firmware/esphome/galaxy-evolve-v0.3-dev.local.yaml "$DIAG_CONFIG"
   fi
   chmod 600 "$DIAG_CONFIG"
   ```

2. In the diagnostic copy, set `esphome.build_path` to `build/galaxy-lamp-v0.3-dev-diagnostic`. Keep the other `esphome` settings. Replace the `logger` block with:

   ```yaml
   logger:
     hardware_uart: UART1
     baud_rate: 115200
     level: DEBUG
   ```

3. Validate and compile that copy. Use the same ESPHome environment as for the regular build. [Build guide](build.md#validate-and-compile)

   ```bash
   .venv-v0.3-dev/bin/esphome config "$DIAG_CONFIG" > /dev/null
   .venv-v0.3-dev/bin/esphome compile "$DIAG_CONFIG"
   ```

4. Inspect and install the diagnostic UF2 from `firmware/esphome/.esphome/build/galaxy-lamp-v0.3-dev-diagnostic/.pioenvs/galaxy-evolve-lamp-01/firmware.uf2`. Use this file as `UF2` in the flashing guide. Keep the laser disconnected while the enclosure is open. [Serial flashing guide](flash.md#check-the-exact-image) · [UART wiring](wiring.md#pcb-connections)
5. With the diagnostic firmware running, read UART1 logs using the same diagnostic YAML. Set `PORT` to the actual adapter port.

   ```bash
   PORT=/dev/ttyUSB0
   .venv-v0.3-dev/bin/esphome logs "$DIAG_CONFIG" --device "$PORT"
   ```

Keep logs private because they can contain credentials. Reinstall the regular UF2 to turn logging off again.
