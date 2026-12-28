# Nigecue SK20 ESPHome configuration

This directory is reserved for the model-specific YAML for the **Nigecue SK20 with a Tuya CB3S / BK7231N**. It contains the [hardware reference](../../../docs/sk20/overview.md), the [placeholder template](sk20-nebula-v0.1-dev.yaml) (not flashable; pins unvalidated for CB3S) and the [flash guide](../../../docs/sk20/flash.md) covering CloudCutter and UART as equal options.

The [Evolve YAML](../galaxy-evolve-v0.3-dev.yaml) targets the BlissLights Evolve with a Tuya CBU.

## External references (SK20 strand only)

- [M4GNV5/esphome-SK20-Nebula-Light](https://github.com/M4GNV5/esphome-SK20-Nebula-Light): complete ESPHome configuration and cloudcutter-based flashing guide (no disassembly) for the Tuya SK20 nebula light. **Caution:** that repo targets the older SK20 hardware revision with a Tuya **WB3S / BK7231T** module (firmware `oem_bk7231t_light3_laser_nanxin`), not this project's CB3S / BK7231N revision. Its pin assignments (motor P6, laser P8, RGB P9/P24/P26, button P14, button LEDs P1/P7) and its button polarity (GPIO14, `INPUT_PULLDOWN_16`, `inverted: true`) are therefore unvalidated for our unit and must not be copied into a CB3S YAML without hardware verification. Useful as a structural template (RGB + laser lights, motor fan, scene select, button click/multi-click, auto-off timer) and for the SK20 flashing path via tuya-cloudcutter.
- Upstream discussions referenced there: [kireque/esphome_nebula_light](https://github.com/kireque/esphome_nebula_light), [fonix232/esphome_nebula_light](https://github.com/fonix232/esphome_nebula_light).

SK20 material stays in this strand; the Evolve roadmap and wiring guides remain Evolve-only.
