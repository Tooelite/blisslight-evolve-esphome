# Flash ESPHome on the Nigecue SK20 (Tuya CB3S / BK7231N)

Target hardware: **Nigecue SK20** on `ST60_Control_Board_V2.4` with a **Tuya CB3S / BK7231N** module (see [hardware identification](overview.md)). The [placeholder YAML](../../firmware/esphome/sk20/sk20-nebula-v0.1-dev.yaml) is not flashable; copy it to an ignored local file and fill the `INSERT_*` values.

Two flash paths are documented as equal options; decide on the device. Both require a **full flash backup first**.

## 0. Backup (mandatory, both paths)

Take a complete raw flash dump over UART before any write (BK7231N has a ROM download mode as a safety net; BK7231T does not). Store the dump privately; it contains calibration, MAC and credentials. The Evolve backup and readback procedures in [docs/evolve/flash.md](../evolve/flash.md) describe the general ltchiptool workflow; the CB3S UART pinout differs from the CBU and must be taken from the [Tuya CB3S datasheet](https://developer.tuya.com/en/docs/iot/cb3s?id=Kai94mec0s076) and verified on the board pads.

## 1. Tuya CloudCutter (OTA, no disassembly)

Based on [M4GNV5/esphome-SK20-Nebula-Light](https://github.com/M4GNV5/esphome-SK20-Nebula-Light):

1. Build the ESPHome image and convert it to a Tuya OTA package (`image_bk7231n_app.ota.ug.bin` style) into `custom-firmware/` of [tuya-cloudcutter](https://github.com/tuya-cloudcutter/tuya-cloudcutter).
2. Put the lamp into slow-blinking AP mode (long-press the device button twice).
3. Run `sudo ./tuya-cloudcutter.sh`, choose "Flash 3rd Party Firmware", manufacturer/device **Tuya Generic**, then the SK20 entry.

**Caution:** the M4GNV5 guide uses the profile `1.1.2 - BK7231T / oem_bk7231t_light3_laser_nanxin` for the **WB3S/BK7231T** revision. Our CB3S/BK7231N revision needs its own firmware ID and a BK7231N image; BK7231T and BK7231N binaries are not cross-compatible. CloudCutter only works on unpatched Tuya firmware; if the exploit is patched, use the UART path.

## 2. UART (serial, download mode)

Analogous to the [Evolve UART flashing](../evolve/flash.md): identify the adapter port, wire crossed TXD/RXD plus common GND (never connect adapter supply voltage to the PCB), briefly pull CEN to GND to enter download mode, then write with ltchiptool. Disconnect the laser module electrically before flashing and use the original power supply. Verify the CB3S pad names on the board first; do not copy the CBU wiring table.

## Safety and limits

- Never flash Evolve (CBU) images, UF2 files or pin assignments onto the SK20, and vice versa.
- All pin assignments and the button polarity in the placeholder YAML are unvalidated WB3S values; verify them on the hardware before relying on them.
- The Android app (Bliss Lite) support is an outlook: it needs the encrypted native API (key in the YAML) on TCP 6053 and a verified entity mapping. Not yet tested.

[SK20 overview](overview.md) · [Evolve documentation](../evolve/overview.md)
