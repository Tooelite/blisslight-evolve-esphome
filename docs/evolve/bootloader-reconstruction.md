# Check an Evolve bootloader backup

For the **BlissLights Evolve SKY-EVOLVE-B-RCWB** with a Tuya CBU / BK7231N. Use this guide to check an existing 2 MiB raw image offline. The example uses the public recovery archive. You can run it without a projector, a serial adapter or private project files.

[UART backups](flash.md#uart-backup-procedures) · [Read errors](troubleshooting.md#flash-read-fails-at-address-zero) · [Emulator roadmap](emulator-roadmap.md#own-device-full-dump)

> [!IMPORTANT]
> Keep the original reads unchanged. The checker reads a local file and reports results. It never writes to the projector or fills in missing data. A successful check alone cannot establish that an image is safe to restore.

## Check a local image

Run the following from the repository root with Python 3.9 or later. The [checker](../../scripts/check_evolve_backup.py) uses the Python standard library.

**Try the public example.** Follow only [step 1 of the recovery guide](recovery.md#1-extract-and-verify) to extract the image and verify its published SHA-256. Stop after the checksum check. Run the checker on the extracted file.

```bash
python3 scripts/check_evolve_backup.py firmware/recovery/recovery-image.bin
```

**Check your own backup.** In the same terminal as the successful [complete flash read](flash.md#back-up-the-complete-flash), check the saved file.

```bash
python3 scripts/check_evolve_backup.py "$full_file"
```

For an earlier backup, replace `"$full_file"` with the path to your private raw BIN. Keep the output with your private read log.

| Result | Interpretation |
| --- | --- |
| `Bootloader checks passed` and exit status 0 | The file has the expected size and its bootloader payload agrees with its embedded checksums. Compare the printed SHA-256 values with your own trusted records. |
| Unexpected file size | Check whether you selected a partial read, an app image, a UF2 or the compressed archive. Do not pad it to 2 MiB. |
| CRC16 mismatch | The message identifies the start of the failing 34-byte frame. Compare that range in an independent read. |
| Header, layout or payload error | Verify the module revision and file format. This checker supports the layout below. A different bootloader revision can fail these assumptions. |

The checker prints hashes for the complete file, bootloader, app, OTA/download, calibration and remaining storage. These are comparison values. The checker cannot determine whether the app runs, whether calibration belongs to your projector or whether an OTA transfer succeeded.

## How the check works

The [LibreTiny CBU layout](https://docs.libretiny.eu/boards/cbu/) places the application at `0x011000`. The preceding 68 KiB contain the bootloader and its metadata. All addresses below refer to raw flash bytes, including the CRC16 fields.

1. Read the last three 34-byte frames before the app, starting at `0x010F9A`. Verify each frame's CRC16/CMS over its first 32 bytes. Removing the two checksum bytes from each frame gives a 96-byte RBL header.
2. Check the header CRC32, the RBL marker, the partition name and the two size fields. The tested layout declares 59,932 payload bytes and 59,936 padded bytes.
3. Check 1,873 payload frames starting at address zero. Compare FNV-1a over the 59,932 payload bytes with the header. For the payload CRC32 calculation, append four `0x04` bytes in memory. The file stays unchanged.

The header supplies expected values independently of any donor selection. The checks cover the declared payload and header. They do not authenticate the firmware or validate every byte of the space between them.

## When the first sector cannot be read reliably

On one Evolve, a full read with ltchiptool 4.15.0 and bk7231tools 2.1.2 repeatedly stopped at the first CRC check. The tool checks 32 KiB before releasing the eighth 4 KiB block. The resulting 28,672-byte file contained seven blocks. Its length was unrelated to the location of the unstable bytes.

A [read starting at sector 1](flash.md#crc-failure-at-address-zero) succeeded, and its app region matched a separate read. Comparing the raw samples showed that the differences were confined to the first 510 bytes. The device CRC command reads flash separately from the UART data transfer. The two operations can return different results when reads vary.

| Checks on the project unit | Finding |
| --- | --- |
| 25 initial samples | The data from `0x0001FE` to the end of sector 0 agreed. |
| 500 additional reads | No complete first sector matched the reference. Every sample differed at `0x0000F6`. |
| Four controlled CEN resets with automatic chip detection skipped | Neither the first nor the second read produced a matching sector in any cycle. |

These observations apply to one unit. They do not establish flash damage or a general BK7231N limitation. Repeating the same read did not resolve the fault.

### Which bytes were reconstructed?

The private image preserved the ESPHome installation present during acquisition. The ranges below include both endpoints.

| Flash range | Bytes | Source |
| --- | ---: | --- |
| `0x000000–0x0001FD` | 510 | Common prefix from 60 comparison images |
| `0x0001FE–0x000FFF` | 3,586 | Projector read, consistent across the initial samples |
| `0x001000–0x1FFFFF` | 2,093,056 | Projector read with device CRC checks enabled |

The reconstructed payload passed the checks against the projector's own RBL header. A separate comparison of all 69,632 bootloader bytes, including the space outside the declared payload, matched the [verified community recovery image](../../firmware/recovery/README.md).

To repeat that last comparison after verifying the public example, use the following command with your own complete image.

```bash
cmp -n 69632 "$full_file" firmware/recovery/recovery-image.bin &&
  echo "The complete bootloader regions match."
```

A difference can indicate a different revision. Keep both inputs intact and investigate the difference. A match covers only the bootloader region. It gives no reason to copy another projector's calibration, credentials or identity.

The private reconstruction remains labeled as such. A direct, verified sector-0 read and a physical restoration are still unproven.
