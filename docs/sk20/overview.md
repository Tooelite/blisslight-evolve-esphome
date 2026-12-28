# Nigecue SK20

| Hardware | Identification |
| --- | --- |
| Projector | Nigecue SK20 LED Star Light |
| Main PCB | `ST60_Control_Board_V2.4` |
| Module | Tuya CB3S |
| MCU | Beken BK7231N |
| ESPHome board profile | `bk72xx` with `board: cb3s` |

These identifiers describe the CB3S revision. Check the module label and PCB revision on your unit. [Tuya CB3S datasheet](https://developer.tuya.com/en/docs/iot/cb3s?id=Kai94mec0s076) · [LibreTiny board profile](https://docs.libretiny.eu/boards/cb3s/)

Firmware is currently available for the Evolve. Use its pin assignments, UF2 and recovery image only with matching Evolve hardware. [Evolve guide](../evolve/overview.md) · [SK20 configuration directory](../../firmware/esphome/sk20/README.md) · [Flash guide](flash.md) · [Placeholder YAML](../../firmware/esphome/sk20/sk20-nebula-v0.1-dev.yaml)

This area mirrors the structure of the [Evolve documentation](../evolve/overview.md). The SK20 strand is prepared but not yet worked on: the flash guide covers both paths (CloudCutter OTA and UART) as equal options, and the placeholder YAML carries WB3S pin values that are unvalidated for the CB3S revision. No Evolve content is validated for this hardware.

[All projectors](../../README.md#projectors)
