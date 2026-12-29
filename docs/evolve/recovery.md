# Restore the complete original firmware

This procedure restores the original firmware from a complete **2 MiB raw flash dump** of another BlissLights Evolve with a Tuya CBU / BK7231N module. Compatibility depends on the hardware revision. [Archive, source and checksums](../../firmware/recovery/README.md) · [Model compatibility](wiring.md#model-compatibility)

> [!WARNING]
> Disconnect the laser module before powering the opened projector or flashing. A full restore overwrites the bootloader, firmware and device-specific data, including stored settings and potentially calibration. Use a backup from your own projector when available. [Flash safety](flash.md#disconnect-the-laser)

The dump includes a CRC-valid bootloader RBL header at `0x10F9A`, an application scan from `0x11000` and Tuya storage data from `0x1EE000`. Write the complete raw BIN at offset zero. The CRC-stripped application length `0xDEAC0` is not the raw-image write length.

## 1. Extract and verify

From the repository root:

```bash
tar -xOzf firmware/recovery/evolve-reference-firmware-bk7231n-v1.0.tar.gz \
  'readResult_BK7231N_QIO_bliss_2023-14-6--12-56-58.bin' \
  > firmware/recovery/recovery-image.bin

(
  cd firmware/recovery && sha256sum -c SHA256SUMS
)
```

Only continue if extraction succeeds and the check reports `recovery-image.bin: OK`. [`SHA256SUMS`](../../firmware/recovery/SHA256SUMS) identifies the exact documented 2 MiB raw payload. The gzip container is deliberately not hash-pinned because recompression can change its bytes without changing that payload. Stop on any extraction or checksum error. The extracted binary is Git-ignored.

## 2. Identify the target

Follow [FT232 wiring](wiring.md). Use 3.3 V UART I/O, crossed RX/TX, a shared GND and a brief CEN-to-GND reset while `ltchiptool` waits. Identify the actual adapter and set `PORT` as described in the [serial-port checks](flash.md#find-and-check-the-serial-port); prefer its stable `/dev/serial/by-id/…` path. `/dev/ttyUSB0` is only an example and must not be used unless it is the port you identified.

```bash
PORT=/dev/ttyUSB0  # Example only; replace with the identified adapter.
ls -l "$PORT"
ltchiptool flash info bk7231n -d "$PORT"
```

Confirm **BK7231N** and **2 MiB flash**. Stop if either differs. Keep the same verified `PORT` for the write step.

[Save a complete backup](flash.md#back-up-the-complete-flash) of the target before overwriting it. Keep this file separate from the image you intend to restore. If the read fails, [diagnose the failure](troubleshooting.md#flash-read-fails-at-address-zero) before proceeding.

## 3. Write the complete raw image

Check the installed tool's syntax with `ltchiptool flash write --help` before proceeding:

```bash
ltchiptool flash write \
  -d "$PORT" \
  -f bk7231n \
  -s 0x000000 \
  -S 0x000000 \
  -l 0x200000 \
  -c \
  firmware/recovery/recovery-image.bin
```

| Option | Meaning | Value |
| --- | --- | --- |
| Input | Complete original raw BIN | `recovery-image.bin` |
| `-S` | Source-file offset | `0x000000` |
| `-s` | Target-flash offset | `0x000000` |
| `-l` | Transfer length | `0x200000` |
| `-c` | Sector CRC validation | Enabled |

Before the first normal boot, [read the full flash](flash.md#back-up-the-complete-flash) into a new file and compare it byte for byte with the raw image you wrote. For the archive above, run the following command with `full_file` set to the new readback file.

```bash
cmp firmware/recovery/recovery-image.bin "$full_file"
```

Exit status 0 means the files match. Stop on any difference or read error. The first boot can change stored settings.

## 4. Verify functionality

Keep the laser disconnected during open-enclosure checks of serial boot, RGBW, motor, local controls and Wi-Fi. Evaluate the laser only with the enclosure closed and the electrical precautions in the flash guide observed. Check operation after a power cycle separately. Original cloud functionality may require services that are unavailable.

## Returning to ESPHome

Once the readback matches and the original firmware starts after a cold power cycle, check the cable button and RGBW output locally. If either fails, investigate before writing again. To switch back, [build the Evolve UF2](build.md) and [install it over UART1](flash.md#flash-sequence). Let ltchiptool read the addresses from the UF2. **Never apply raw full-flash offsets to a UF2 image.** After a cold start, [confirm the running firmware](troubleshooting.md#confirm-the-running-firmware) over the encrypted API.
