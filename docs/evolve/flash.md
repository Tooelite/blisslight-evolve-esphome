# Flash ESPHome firmware

For the **BlissLights Evolve SKY-EVOLVE-B-RCWB** with the **Tuya CBU / BK7231N** module. [Model compatibility](wiring.md#model-compatibility)

[OTA update](#update-over-wi-fi-ota) · [Serial preparation](#before-connecting-the-projector) · [Wiring](#wiring) · [UART backups](#uart-backup-procedures) · [Serial flashing](#flash-sequence) · [CEN reset](#cen-reset-for-the-first-flash) · [First boot](#verify-after-first-boot) · [Troubleshooting](#if-a-step-fails)

## Update over Wi-Fi (OTA)

- **First ESPHome installation.** Use the USB-UART procedure below.
- **ESPHome with native OTA already installed.** Send a compiled image over Wi-Fi for a version update or a YAML change. [OTA update guide](ota.md)

> [!WARNING]
> For serial flashing, disconnect all power before opening or rewiring the projector. Electrically unplug the laser before powering the opened device or flashing firmware over UART. [Power and laser safety](#power-supply---required)

## Flashing adapter used

**Waveshare FT232 USB UART Board (Type A), SKU 6170**, with 3.3 V TTL logic.

<img src="../../images/waveshare-6170-ft232-type-a.jpg" alt="Waveshare 6170 FT232 Type A adapter with a USB-A plug and a six-pin UART header" width="460">

*Manufacturer's product photo.* [Waveshare product page](https://www.waveshare.com/ft232-usb-uart-board-type-a.htm)

## Before connecting the projector

### Power supply - required

- **Power the projector PCB from its original adapter.** The Waveshare board cannot supply enough current.
- **Use the 3.3 V jumper for UART logic only.** Keep FT232 VCCIO, 3V3 and 5V disconnected from the projector's power pins.
- Connect only crossed **TXD/RXD** and a shared **GND** between the FT232 and projector. The separate reset bridge connects **GND to CEN** briefly.
- Disconnect both power sources before changing the wiring.

### Disconnect the laser

The manufacturer's rear label identifies the projector as a **Class 2 laser product** (IEC 60825-1 Ed. 3, 2014, diode laser, maximum output <1 mW).

- With all power off, identify the actual laser connector on the hardware. Wire colors alone are insufficient.
- **Unplug the laser module from the main PCB** and insulate the disconnected connector. Software-off and motor disconnection cannot provide electrical isolation for the laser.
- Leave the laser unplugged during serial flashing and initial checks. Reconnect it only with power off, after verifying the other functions, and for operation with the enclosure closed.

### Check ltchiptool and keep a backup

- Run the commands from the repository root. Install **ltchiptool 4.15.0**, or verify the version and command syntax of your existing installation. [Build guide](build.md#install-ltchiptool-for-image-inspection-and-serial-flashing)
- Back up the checked UF2, its recorded **SHA-256** and the matching private YAML. Flash only an image built with that private configuration.
- Keep a verified backup from **your projector** before overwriting it if you need to preserve the previous installation, device identity or settings. The community recovery reference comes from another device. [Recovery reference](recovery.md)

```bash
command -v ltchiptool
ltchiptool --version
ltchiptool flash read --help
ltchiptool flash write --help
```

### Find and check the serial port

Plug the USB adapter into the computer with the projector disconnected.

```bash
ls -l /dev/serial/by-id/
ls -l /dev/ttyUSB*
```

- Identify the adapter by unplugging and reconnecting it if needed. Prefer its stable `/dev/serial/by-id/…` path. Treat USB detection as a check of adapter presence only. Verify UART voltage and PCB wiring separately.
- Set `PORT` to the actual adapter path. Use `/dev/ttyUSB0` in the example only if it is the port you identified.

```bash
PORT=/dev/ttyUSB0
ls -l "$PORT"
id
fuser "$PORT"
```

| Check | Action |
| --- | --- |
| Port busy | Close ESPHome log viewers, serial terminals and any other process using the port. |
| `fuser` exits with status 1 | This usually means no process has the port open. |
| `fuser` unavailable | Install Debian's `psmisc` package or check port use with the system tools you already have. |
| `Permission denied` | Check the device's group and your membership. Debian commonly uses `dialout`. Obtain the appropriate group access and log in again. Keep the toolchain under your regular user and retain the device's normal access restrictions. |

### Check the exact image

For a backup only, skip to [Wiring](#wiring). For a write, set `UF2` to the exact file from your [private build](build.md) or its verified archive. Replace the example path below if needed. Use the same terminal where you set `PORT`.

```bash
UF2=firmware/esphome/.esphome/build/galaxy-lamp-v0.3-dev/.pioenvs/galaxy-evolve-lamp-01/firmware.uf2
test -s "$UF2"
ltchiptool flash file "$UF2"
ltchiptool uf2 info "$UF2"
sha256sum "$UF2"
```

- **Stop if the file is missing or any check fails.** Both ltchiptool inspection commands read the local file without contacting the device.
- Require a recognized UF2 with family **BK7231N** and board **cbu**. Match the LibreTiny version to the one recorded for the intended build.
- Compare the **SHA-256** with the hash recorded for this exact private build or backup. Keep the same file for writing. A newly printed hash needs that known value for comparison.

## Wiring

1. Check that the adapter jumper selects **3V3** and verify the UART voltage is **3.3 V**.
2. Disconnect all power. Confirm the laser is unplugged and remove any FT232 TXD–RXD loopback wire.
3. Connect the projector and adapter using the wiring table. [Breadboard wiring table](wiring.md#example-wiring) · [PCB photographs and jumper wires](wiring.md#pcb-connections)

## UART backup procedures

| What do you need? | Start here | What you keep |
| --- | --- | --- |
| Preserve the current installation before flashing | [Complete flash](#back-up-the-complete-flash) | All 2 MiB, including the projector's settings and calibration |
| Save the installed application for comparison | [App partition](#back-up-only-the-app-partition) | The raw application region only |
| A full read fails at `0x0` | [Read from sector 1](#crc-failure-at-address-zero) | All but the first 4 KiB, with a different file offset |
| Restore the community firmware | [Recovery guide](recovery.md) | A separate write procedure using another projector's image |

**Tested on the project unit with ltchiptool 4.15.0.** The app read and the read from sector 1 completed with CRC checking at 115200 baud. The full read failed its first CRC check. The [case study](bootloader-reconstruction.md#when-the-first-sector-cannot-be-read-reliably) explains the limits of the resulting backup.

**Before reading**, complete the [power and laser checks](#before-connecting-the-projector), [identify the port](#find-and-check-the-serial-port) and [check the wiring](#wiring). Connect the adapter over USB and power the projector from its original supply. If the reader waits at `Connecting`, follow the [CEN reset instructions](#cen-reset-for-the-first-flash). Leave CEN alone once the read starts.

Run the setup below once in Bash on Linux. Keep the same terminal for the commands that follow. They use `PORT` from the port check and [ltchiptool](build.md#install-ltchiptool-for-image-inspection-and-serial-flashing) on your path.

```bash
umask 077
BACKUP_DIR="$HOME/.local/state/blisslight-evolve-esphome/backups"
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
```

Keep the images, hashes and terminal output private. Flash contents can include Wi-Fi credentials, API keys and device identifiers. Run each read separately and check its result before continuing.

### Back up the complete flash

**Procedure 1 - read-only.** This reads all 2,097,152 bytes from address zero, including the bootloader, app, OTA/download area and configuration. ROM and eFuses are not part of this flash read.

```bash
full_file="$BACKUP_DIR/galaxy-evolve-full-$(date +%Y%m%d-%H%M%S).bin"
ltchiptool flash read -c -B 115200 -b 115200 \
  -d "$PORT" \
  -t 60 -s 0x0 -l 0x200000 bk7231n "$full_file" &&
  test "$(stat -c %s "$full_file")" -eq 2097152 &&
  sha256sum "$full_file"
```

A completed read exits with status 0, covers the full range and prints the SHA-256 after checking the size. Save the hash with the read log. The hash lets you check the file again after copying it.

For the documented Evolve bootloader you can also [check the RBL header and payload](bootloader-reconstruction.md#check-a-local-image). A failed check needs investigation before you use the image.

### CRC failure at address zero

Keep the failed file separate. A 28,672-byte fragment can result from the first 32 KiB CRC check. The file length does not locate the faulty byte. [Interpret the error](troubleshooting.md#flash-read-fails-at-address-zero)

If the failure repeats, read from `0x1000` with CRC checking enabled. This preserves 2,093,056 bytes while you investigate the first sector.

> [!WARNING]
> File offset zero in this partial backup maps to flash address `0x1000`. Never write this file at address zero. Defer any firmware update that requires a complete backup until you can account for the missing sector.

```bash
tail_file="$BACKUP_DIR/galaxy-evolve-from-0x1000-$(date +%Y%m%d-%H%M%S).bin"
ltchiptool flash read -c -B 115200 -b 115200 \
  -d "$PORT" -t 60 -s 0x1000 -l 0x1FF000 bk7231n "$tail_file" &&
  test "$(stat -c %s "$tail_file")" -eq 2093056 &&
  sha256sum "$tail_file"
```

After a successful read, [save the app separately](#back-up-only-the-app-partition) and [compare the overlap](#compare-the-two-reads). Keep both originals unchanged.

### Back up only the app partition

**Procedure 2 - read-only.** Save the raw app partition from `0x11000` up to the start of the OTA area at `0x12A000`. The bootloader and device settings are outside this range.

```bash
app_file="$BACKUP_DIR/galaxy-evolve-app-$(date +%Y%m%d-%H%M%S).bin"
ltchiptool flash read -c -B 115200 -b 115200 \
  -d "$PORT" \
  -t 60 -s 0x11000 -l 0x119000 bk7231n "$app_file" &&
  test "$(stat -c %s "$app_file")" -eq 1150976 &&
  sha256sum "$app_file"
```

Require exit status 0 and exactly 1,150,976 bytes. The checksum is printed only after the read and size check succeed. This raw partition image is not a UF2 and not a complete flash backup; do not rename it or assume that it satisfies the emulator's separate input-format checks.

### Compare the two reads

Run this after the **sector 1** and **app** reads both succeed. The app starts at flash address `0x11000`. Subtracting the partial backup's start address of `0x1000` gives file offset `0x10000` (65,536 bytes).

```bash
test "$(stat -c %s "$tail_file")" -eq 2093056 &&
  test "$(stat -c %s "$app_file")" -eq 1150976 &&
  cmp -i 65536:0 -n 1150976 "$tail_file" "$app_file" &&
  echo "App partition matches the partial backup."
```

Only the final message confirms a match. If it is missing, check both read logs and the two file sizes. A successful comparison covers the app partition. The first sector is outside both reads.

## Flash sequence

### CEN reset for the first flash

**If the projector is still running the original firmware, use the manual CEN reset in step 3 below.** Start ltchiptool first. Briefly grounding CEN holds the BK7231N in reset. Releasing CEN lets the chip start while ltchiptool is waiting on UART1, so the tool can establish the connection in download mode. [LibreTiny serial flashing reference](https://docs.libretiny.eu/docs/platform/beken-72xx/)

### Write and verify the transfer

**Procedure 3 - writes to the lamp.** Use only the exact UF2 that passed the checks above. This command flashes an application UF2; it does not restore a complete raw BIN backup. An independent readback is a separate check and is not implied by this command.

1. **Power on.** Connect the Waveshare to the computer over USB, then connect the PCB to its original power adapter. Keep the laser disconnected.
2. **Start the write.** Confirm the checked port, image and wiring before you decide to flash.

   ```bash
   ltchiptool flash write -c \
     -d "$PORT" \
     -t 60 "$UF2"
   ```

3. **Enter download mode.** When ltchiptool waits for the chip, briefly bridge **10B (GND)** to **12B (CEN)** and release the bridge immediately.
4. **Wait for completion.** Keep power and the USB adapter connected and leave reset alone while the tool writes and verifies. Require **exit status 0 and no reported write or verification error**. Save the image hash and transfer result privately.

| Option | Purpose |
| --- | --- |
| `-d "$PORT"` | Uses the serial adapter you checked. |
| `-c` | Enables ltchiptool's hash and CRC checks. |
| `-t 60` | Allows 60 seconds to connect to the chip. Wi-Fi association after boot has its own timing. |

Leave baud rate selection to ltchiptool for this UF2 write. The UF2 supplies the target layout. The explicit 115200 baud settings and raw offsets above apply to reads.

**Independent check on the project unit.** After the UART recovery, a fresh [app read](#back-up-only-the-app-partition) matched both regions written by the verified UF2. For your own build, use the offsets and lengths from that exact UF2. Compare each region at its flash offset minus `0x11000` in the app backup. A hash of the UF2 container cannot be compared directly with a hash of the raw partition.

The writer normally starts the application after the transfer, with no manual reset required. Its verification covers the transfer. A complete independent flash readback and boot or Wi-Fi verification are separate checks.

## Verify after first boot

Keep the laser disconnected throughout open-enclosure checks.

1. **Wi-Fi.** Keep the configured **2.4 GHz** network available. Look for a **currently connected** projector and its current IP in the router. A saved router entry alone is insufficient. Use the router and encrypted API to confirm connection rather than relying on a fixed boot time.
2. **Encrypted API.** Connect with the key from the matching private YAML. Compare the reported firmware version and build time with the intended build when available. [Home Assistant connection guide](connect.md)
3. **Projector functions.** Test RGBW, motor and button separately. Treat a deliberate power-cycle test, repeated starts, [OTA](ota.md) and longer observation as separate checks. Reconnect the laser only with power disconnected and for operation with the enclosure closed.

### Serial and API logging

- The supplied configuration disables normal ESPHome serial and API logging. A quiet terminal alone cannot establish a boot failure. The BootROM or SDK may still produce output.
- To enable ESPHome logging, build and flash a separate diagnostic configuration. [Logging instructions](troubleshooting.md#logging)

## If a step fails

- **Port missing or busy.** Recheck the port path, close its other users and resolve permissions before retrying. Disconnect both power sources before touching the wiring.
- **No chip connection.** Check original power, crossed TX/RX and shared GND. After a connection timeout, restart the command and repeat the brief CEN bridge once it waits again. Keep reset untouched during an active transfer.
- **Unexpected chip or layout, or repeated CRC errors.** Stop and recheck the image, wiring, voltage and power before another write. Keep verification enabled and use the supplied image layout.
- **Interrupted or failed write.** Treat firmware completeness as unknown. Keep the checked image and private error output. Correct the connection or power issue, then retry that same image. Leave full-chip erasure and another device's raw dump out of this retry.
- **Transfer succeeds but Wi-Fi or API is unavailable.** Check the running build and network separately. Verify application behavior separately after a successful transfer. Gather evidence before changing the MAC, GPIO assignments or framework. [Operational checks](troubleshooting.md)

## References

- [LibreTiny CBU](https://docs.libretiny.eu/boards/cbu/)
- [Beken serial flashing](https://docs.libretiny.eu/docs/platform/beken-72xx/)
- [ltchiptool](https://docs.libretiny.eu/docs/flashing/tools/ltchiptool/)
