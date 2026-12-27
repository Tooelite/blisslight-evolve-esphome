# Waveshare FT232 USB UART Board (Type A, SKU 6170)

USB-A adapter with FT232RL, used for UART1 on the **CBU / BK7231N**. [Manufacturer specifications](https://www.waveshare.com/product/ft232-usb-uart-board-type-a.htm).

## USB-C power-cable button (important)

The physical button is located in the **original BlissLights Evolve USB power cable** (user-reported; the cable and its electrical behavior have not yet been measured in this project). This is a different hardware fact from a button directly connected to a CBU GPIO.

Therefore, **GPIO14 is not a verified mapping for this physical cable button**. The earlier `Button = GPIO14` shorthand must be treated as an unverified firmware hypothesis, not as confirmed wiring. It remains open whether the button switches the supply, communicates over USB-C or another signaling path, and how any resulting signal reaches the projector PCB.

For emulator and firmware work, a simulated GPIO14 transition alone is **not** a test of the physical cable button. A test must state whether it models only a hypothetical CBU input or the actual cable/power path. Do not change YAML pull-up/pull-down settings or perform hardware measurements based only on the old GPIO14 assumption. Continue to use the original power supply for the projector and observe the laser and power safety rules below.

## Wiring

**Power supply: use the projector's original power adapter.** The Waveshare FT232 USB UART Board (Type A, SKU 6170) cannot supply enough current for the projector PCB. The 3.3 V jumper sets UART logic voltage, not PCB power. **Never connect FT232 VCCIO, 3V3 or 5V to the PCB power pins.** Connect a common GND and crossed TXD/RXD only; use GND briefly for CEN reset. Disconnect all power before changing wiring.

| FT232 | CBU / BK7231N |
| --- | --- |
| GND | GND |
| TXD | RX1 / P10 / GPIO10 |
| RXD | TX1 / P11 / GPIO11 |
| RTS, CTS, DTR | Not connected |
| GND briefly | CEN (manual reset only) |

Confirm the actual board pads and jumper positions before wiring. Do not assume that an FT232 USB ID identifies the jumper setting.

Header pin order with USB-A at the bottom: **CTS#, RTS#, RXD, TXD, GND, VCCIO** (left to right). Set the yellow VCCIO jumper between **VCCIO and 3V3**. Verify the voltage before connecting the projector.

<img src="../images/waveshare-ft232-pinout.png" alt="Waveshare FT232 pinout" width="680">

<img src="../images/waveshare-ft232-uart1.png" alt="Waveshare FT232 to BK7231N UART1 wiring" width="680">

## PCB connections

**Component side (CBU module)**

<img src="../images/evolve-pcb-front.png" alt="BlissLights Evolve PCB component side with device identifiers redacted" width="680">

**Solder side (UART pads)**

<img src="../images/evolve-pcb-rear-pinout.png" alt="BlissLights Evolve PCB solder-side pinout" width="680">

**Serial pad detail**

<img src="../images/evolve-pcb-pad-detail.png" alt="Close-up of PCB 3V3, TX, RX, GND and Reset pads" width="560">

The PCB solder-side pads connect to the breadboard as follows:

| PCB pad | Breadboard (PCB side) | Breadboard (FT232 side) | FT232 |
| --- | --- | --- | --- |
| RX | 6A (red) | 6E | TXD |
| TX | 8A (brown/gray) | 8E | RXD |
| GND | 10A (black) | 10E | GND |
| Reset / CEN | 12A | 12B for momentary GND bridge | No direct connection |
| 3V3 | Not connected | Not connected | Not connected |

The A-E contacts within each numbered row are internally connected. Briefly bridge **10B (GND)** to **12B (CEN)** for reset, then remove the bridge.

## Breadboard reset connection

<img src="../images/waveshare-breadboard-reset.png" alt="Breadboard UART and CEN reset wiring" width="680">

Breadboard rows A-E are internally connected. **10B is GND** and **12A carries CEN**. Briefly bridge **10B to 12B** to reset the BK7231N, then remove the bridge.


## Adapter check (projector disconnected)

```bash
lsusb -d 0403:6001
ls -l /dev/serial/by-id/
ls -l /dev/ttyUSB*
fuser /dev/ttyUSB0 || true
```

Use the actual adapter port in the commands below. USB detection confirms the adapter is present; it does not prove UART wiring or communication with the projector. Keep TXD and RXD crossed to the PCB as illustrated, without an adapter TXD–RXD bridge.

## Image preflight (no serial connection)

```bash
UF2=firmware/esphome/.esphome/build/galaxy-lamp-v0.3-dev/.pioenvs/galaxy-evolve-lamp-01/firmware.uf2
test -s "$UF2" && sha256sum "$UF2"
```

Verify UF2 metadata and flash address ranges for BK7231N before writing. An ESPHome UF2 is not a raw flash dump.

## Chip identification (requires download mode)

Disconnect the laser before powering the opened device. Connect the crossed UART1 lines and GND, then power the projector from its original supply. This identification does not write flash, but entering download mode interrupts the running firmware.

```bash
ltchiptool flash info bk7231n -d /dev/ttyUSB0
```

While the tool waits for a connection, briefly pull **CEN to GND** and release it. Confirm the BK7231N device identity and flash capacity. Do not hold CEN low continuously.

**Disconnect the laser module electrically before flashing.** See [ESPHome serial flashing](flash.md) for the safety requirements and steps. A UF2 application and a [full raw recovery image](recovery.md) are different image types.
