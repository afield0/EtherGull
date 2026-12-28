# EtherGull

EtherGull is a handheld Ethernet tester for checking link health, identifying the switch port behind a jack, and comparing the network with an expected configuration. A single PoE cable powers the device, and a 2-inch screen cycles through results automatically. The design needs no battery, buttons, or microSD card.

**Project status** — This repository contains the initial design and hardware bring-up plan. Firmware, display compatibility, power-loss resilience, and startup time still need verification on the selected hardware.

## Hardware

| Component | Selection and intended use |
| --- | --- |
| Mainboard | Luckfox Lume T153 with a quad-core Cortex-A7 up to 1.6 GHz, RISC-V E907 coprocessor, 128 MB DDR3, and two Gigabit Ethernet ports. [Board specifications](https://wiki.luckfox.com/Luckfox-Lume/Introduction/) |
| Power and programming | IEEE 802.3af PoE module on the kit's PoE-capable Ethernet port (planned ETH0). USB-C provides programming and auxiliary power. The board also exposes a USB 2.0 host port. [PoE interface](https://wiki.luckfox.com/Luckfox%20Lume/Lume-pinout/POE/) · [PoE kit](https://www.waveshare.com/luckfox-lume.htm) |
| Display | Waveshare 2-inch IPS LCD with an ST7789VW controller. The application will render RGB565 directly over SPI1 on the 40-pin header, with the panel rotated to 320 × 240 landscape. [LCD module](https://www.waveshare.com/2inch-LCD-Module.htm) · [LCD pinout and programming guide](https://www.waveshare.com/wiki/2inch_LCD_Module) |
| Storage | 256 MB onboard SPI NAND for the boot image, OS, and application. An optional FAT32 microSD card supplies INI configuration and diagnostic profiles. |
| Enclosure | Custom 3D-printed handheld housing. |

Estimated hardware budget is **US$50–60**, excluding enclosure development.

### USB serial console wiring

![Luckfox Lume T153 UART0 wiring. Connect physical pin 6 to adapter GND, pin 8 to RXD, and pin 10 to TXD. Leave adapter VCC open.](docs/uart0-wiring.svg)

Disconnect board power and unplug the adapter from USB before wiring. Locate physical pin 1 on the Lume header and follow the even-numbered row to pins **6, 8, and 10**. Use an adapter with **3.3 V TX/RX logic levels** and follow its printed pin labels. Leave its power leads disconnected. [Luckfox UART pinout](https://wiki.luckfox.com/Luckfox%20Lume/Lume-pinout/UART/) · [Board pinout drawing](https://wiki.luckfox.com/Luckfox-Lume/Pinout/)

Plug the adapter into the host, open its serial port at **115200 baud, 8N1, flow control off**, then apply PoE or USB-C power to the board to see the boot log. [Luckfox serial login guide](https://wiki.luckfox.com/Luckfox-Lume/Login/)

### 2-inch LCD wiring

Use the eight-pin **Waveshare 2inch LCD Module (ST7789VW)**. Disconnect PoE, USB power and the serial adapter before wiring. Find pin 1 on the Lume and count **physical header pins** as shown. Match the labels printed on the LCD board, since cable colors and plug orientation can vary.

![Luckfox Lume 40-pin header and eight connections to the Waveshare LCD](docs/lcd-wiring.svg)

| LCD | Lume pin | Signal | Function |
| --- | ---: | --- | --- |
| VCC | 17 | 3.3 V | Match the Lume's logic voltage. Avoid 5 V pins 2 and 4. |
| GND | 20 | Ground | Leaves pin 6 available for the serial console. |
| DIN | 19 | PD12 / SPI1 MOSI | Sends commands and pixels to the LCD. |
| CLK | 23 | PD11 / SPI1 CLK | Serial clock |
| CS | 24 | PD10 / SPI1 CS0 | Hardware chip select, active low |
| DC | 18 | PG14 | Low for commands, high for data |
| RST | 22 | PG15 | Pulse low to reset, then drive high. |
| BL | 11 | PD16 | Drive high to enable the backlight. |

Leave **pin 21 (MISO)** open. Remove any SPI loopback jumper between pins 19 and 21. Keep UART8 disabled because it shares pins 23 and 24 with SPI1.

**Bench verification pending.** DC, RST and BL are proposed EtherGull assignments. Before attaching the LCD, boot the Lume and check that `/dev/spidev1.0` exists and that PG14, PG15 and PD16 are free. Toggle each output and verify 0 V and 3.3 V at its header pin with a meter. Power down again before connecting the display.

[Lume header drawing](https://wiki.luckfox.com/Luckfox-Lume/Pinout/) · [SPI1 pin assignments](https://wiki.luckfox.com/Luckfox%20Lume/Lume-pinout/SPI/) · [Waveshare interface](https://www.waveshare.com/2inch-lcd-module.htm) · [LCD schematic](https://files.waveshare.com/upload/e/ee/2inch_LCD_Module_SchDoc.pdf)

## Firmware design

The Luckfox Buildroot SDK will produce a minimal Linux kernel and BusyBox initramfs. The device will boot from NAND, keep runtime state and logs in RAM, and mount any configuration card read-only. Normal operation must leave persistent storage untouched so that unplugging the cable can serve as the power switch.

A C application will drive the LCD directly and collect diagnostics asynchronously so the display keeps rotating while it waits for network responses. The appliance must work without external services. The default profile must keep internet probes, Ethernet bridging, and IP forwarding disabled.

## First milestone

Complete these checks before implementing network diagnostics. Record the firmware image checksum and board revision with bench results so measurements can be repeated on the same build.

1. **Reproduce the firmware build.** Start from the vendor-supported x86-64 Ubuntu 22.04 environment. Record the SDK archive and SHA-256, build environment, board configuration, and any patches. Build the NAND image from two clean SDK trees, compare image hashes, and account for any differences. [SDK compilation guide](https://wiki.luckfox.com/Luckfox-Lume/SDK-Image-Compilation/)
2. **Verify standalone NAND boot.** With USB-C and microSD disconnected, power the board through PoE and capture the serial boot log on a separate host. Confirm that Linux starts the application from the RAM root and check the mount table for persistent writable filesystems.
3. **Exercise abrupt power removal.** Cut PoE during boot and during steady operation, restore it, and record whether each cold boot reaches the application without intervention. Repeat with a read-only profile card inserted. Compare the firmware partition contents and card contents before and after the series.
4. **Bring up the LCD.** Confirm the SPI1 pin mapping and select GPIOs for data/command, reset, and backlight before wiring. Draw RGB565 color bars, a one-pixel border, and distinct corner labels to verify color order, orientation, offsets, and usable area. Record the working pin map and SPI clock. [Luckfox SPI configuration](https://wiki.luckfox.com/Luckfox%20Lume/Lume-pinout/SPI/)
5. **Measure startup.** On a common external timebase, capture board power availability, a GPIO transition at application entry, and the first visible frame. Across repeated cold starts, report the sample count, median, and worst time for both milestones. The **two-second target** applies to power availability through application entry.

## Planned diagnostics

| Screen | Information |
| --- | --- |
| Ethernet link | Negotiated speed, duplex, and interface error counters |
| Switch and VLAN | LLDP and CDP switch and port identification, advertised VLAN information, and observed VLAN tags |
| Address configuration | DHCPv4 and DHCPv6 results, IPv6 Router Advertisements, and SLAAC address status |
| Connectivity and policy | Profile-selected connectivity checks and observed settings compared with expected network policy |
| Operational technology (OT) | Passive observations from traffic visible on the connected interface |

## License

EtherGull's original software is licensed under the [GNU General Public License, version 2 only](LICENSE) (`GPL-2.0-only`), unless a file specifies otherwise. Third-party components, including the Linux kernel and BusyBox, retain their own licenses and copyright notices.
