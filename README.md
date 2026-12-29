# EtherGull

EtherGull is a handheld Ethernet tester built around the Luckfox Lume T153 and a 2-inch colour display. Plug it into a wall jack to check the negotiated link, identify the switch port, see which addresses the network assigns and test Internet access. The portrait display cycles through the results automatically. No buttons, phone or configuration card are required for everyday use.

**EtherGull also boots Linux with its own [free bootloader](bootloader/README.md).** The Lume’s built-in BootROM loads a 64 KiB image from microSD. EtherGull then trains DDR3, reads the kernel and device tree from FAT32 and starts Linux directly. This path bypasses factory Boot0 and U-Boot and leaves NAND intact.

[Build a standalone card](#standalone-microsd) · [Explore the loader](bootloader/) · [See the benchmarks](#free-bootloader-performance) · [Use the tester](#using-the-tester)

| Gigabit link | LLDP | CDP |
| --- | --- | --- |
| ![Link at 1000 Mbps with full duplex and zero errors](docs/link-preview.png) | ![LLDP switch name, port, PVID and management address](docs/lldp-preview.png) | ![CDP device ID, port, native VLAN and management address](docs/cdp-preview.png) |

*The 240 × 320 previews use the firmware renderer with simulated network data. The header shows the build ID and the bootloader and kernel sources.*

## Free bootloader performance

**Data caching saved about five seconds on each storage path.** In a RAM-based experiment on the Lume, the loader staged the kernel and device tree from quad SPI NAND in **1.76 seconds** and from microSD in **2.17 seconds**. Both paths passed byte-for-byte USB verification.

![Cache off and on at fixed CPU and DDR speeds. Quad NAND went from 6.99 to 1.76 seconds and microSD from 7.37 to 2.17 seconds.](docs/bootloader-timing.svg)

These are [single-board measurements](bootloader/README.md#ram-caching-and-media-benchmarks) with the loader running in RAM through USB FEL, the chip’s recovery mode. Timing includes cache setup and shutdown. It excludes DDR initialization, USB verification, Linux startup and the first LCD frame. The standard boot images still run uncached.

| Improvement | What changed on the bench |
| --- | --- |
| [SD and NAND readers](bootloader/README.md#read-only-nand-verification) | Four-bit, multi-sector SD reads and larger NAND transfers helped cut selection and staging from 19.07 to 8.80 s on SD and 42.85 to 10.55 s on NAND. |
| [Quad SPI](bootloader/README.md#read-only-spi-nand-timing-experiment) | At 24 MHz, four data lines reduced the NAND data read from 5.10 to 2.82 s. |
| [CPU clock](bootloader/README.md#cpu-pll-experiment-in-fel) | Restoring the factory 1,008 MHz CPU speed reduced the uncached quad NAND benchmark from 8.15 to 7.10 s. |
| [DDR3 training](bootloader/README.md#two-stage-ddr3-initialization) | At 933 MHz, all 128 MiB passed two memory patterns. Compared with 480 MHz DDR3, cached SD loading fell from 2.17 to 2.03 s and cached NAND loading improved by 4 ms. |

Each row describes a separate experiment. The [benchmark instructions](bootloader/README.md#ram-caching-and-media-benchmarks) explain how to reproduce the cache comparison.

### What boots today

- **Standalone microSD** passed USB and PoE cold starts. The board reached the portrait UI and negotiated gigabit on both ports in separate tests. DHCP, CDP, both public pings and HTTPS worked. [Try the standalone build](#standalone-microsd).
- **Free NAND loader prototype** checks for a development bundle on SD, then falls back to the installed NAND image. Both selections passed readback checks in RAM, and the SD path reached Linux. The bench board still has its factory NAND boot stages. [NAND installation is experimental](bootloader/README.md#permanent-nand-prototype) and no flash writer is included.
- **Factory U-Boot** remains available for evaluation. The Active image passed a RAM boot and two unattended NAND restarts on USB-C power.

### Cold start and restart timings

**Standalone microSD.** The operator measured about 28–30 seconds from connecting PoE to the first visible NO LINK screen. Linux launched the LCD app at 2.49 seconds of kernel uptime and reported gigabit full duplex at 7.42 seconds. Kernel uptime excludes PoE negotiation and loader time.

**Factory NAND loader.** These [USB-powered restart measurements](docs/development-image.md#nand-installation) start at the first Boot0 serial message.

| Milestone | Earlier passive image | Active image |
| --- | ---: | ---: |
| LCD application launch | 5.52 s | 4.41 s |
| Backlight enabled after frame transfer | Unmeasured | 5.95–5.96 s |
| Ethernet link detected | 12.07 s | 8.85–8.86 s |

## Using the tester

Use one Ethernet cable at a time. With the compatible PoE module fitted, the PoE jack supplies both data and power. For bench development, use USB-C power and the **non-PoE jack** (`eth1`). Use one power source at a time, following the [Luckfox PoE guidance](https://wiki.luckfox.com/Luckfox%20Lume/Lume-pinout/POE/).

The following modes describe the current source build. The link page shows the mode, and an underline marks the displayed port. Green means carrier is present, amber means no carrier and grey means the interface is unavailable. With a link up, available pages rotate every five seconds.

| Mode | Network behaviour |
| --- | --- |
| **Active** | Default without a card. Requests an IPv4 lease, enables IPv6 and runs local and Internet checks. Uses one port, preferring `eth1` when both are connected at selection time. |
| **Silent** | Negotiates link and listens for traffic. Suppresses DHCP, IPv6 configuration, ping, DNS and web requests. |
| **Development** | Uses `eth1` for active tests. The serial bootstrap enables temporary key-only SSH access. |

### Boot paths and the LCD header

Each page shows the running EtherGull application build at left and **loader / kernel** at right. `DEV` plus eight hexadecimal digits identifies the source contents under `src/` and `firmware/`. Run `scripts/firmware-version.sh` to compare a checkout. This ID can change after a RAM deployment and is independent of the Linux kernel version. The right label comes from an explicit kernel command-line tag. Missing, ambiguous or unrecognized tags show `UNKNOWN`. The profile source is independent of the boot path.

| LCD label | Purpose | Status |
| --- | --- | --- |
| `NAND / NAND` | Permanent installation with the free loader and installed kernel | NAND selection and readback verified from RAM |
| `NAND / SD` | Free NAND loader selected a development bundle from the card | SD selection and readback verified from RAM |
| `SD / SD` | Standalone development from the sector-16 SD loader | Verified on the bench |
| `U-BOOT / NAND`, `U-BOOT / SD`, `U-BOOT / RAM` | Evaluation using the factory loader | Existing boot workflows, new labels require updated images or commands |
| `FEL / USB`, `FEL / SD` | USB recovery experiments | Combined selector booted Linux from SD through FEL in RAM |

For the [proposed permanent installation](bootloader/README.md#permanent-nand-prototype), the developer puts a single `EGDEV.BIN` in the first FAT32 partition's root. A normal technician card can hold just `ethergull.ini`. A card with its own boot sector takes precedence on this board, so keep standalone cards separate. The factory loader is still installed on the bench board. It cannot select `EGDEV.BIN` by itself.

### Configure a microSD card

Copy [ethergull.ini](firmware/ethergull.ini) to the root of the first FAT32 partition. Insert the card before power-up. The firmware mounts it read-only, parses the file once and unmounts it. The supplied example selects Silent.

**For networks that prohibit active tests**, first power the device over USB-C with Ethernet disconnected and verify the **SILENT** badge. A detected card with missing or invalid settings selects Silent and shows **SD ERR**. An undetected card looks like no card and selects Active. Verify card handling before relying on a PoE-only start on a restricted network.

For a local-only jack test with expected speed, VLAN and gateway, adapt this example to the site.

```ini
mode=active
checks=yes
internet=no
ipv6=yes
speed=1000
vlan=78
gateway=192.0.2.1
```

Omit expectations you don't need. They control comparisons only. Set `checks=no` to turn off both local and public probes while retaining address assignment. Set `ipv6=no` for IPv4-only testing. [Profile syntax and limits](docs/development-image.md#technician-setup)

### Reading the display

| IPv4 lease | Internet tests | Profile checks |
| --- | --- | --- |
| ![DHCP lease for 192.0.2.42 with gateway and DNS servers](docs/address-preview.png) | ![Cloudflare and Google respond with zero loss, Microsoft HTTPS passes and no captive portal is detected](docs/internet-preview.png) | ![Speed, VLAN 78 and gateway match the configured profile](docs/profile-preview.png) |

*These simulated results show Active mode on ETH1. Run [scripts/lcd-previews.sh](scripts/lcd-previews.sh) with a native C compiler and FFmpeg to regenerate all six previews.*

| Page | What to look for |
| --- | --- |
| Link and health | Speed, duplex, autonegotiation, RX/TX errors, link drops, stable time and recent error rate. The current PHY driver lacks cable-pair testing. |
| LLDP and CDP | Switch name, port ID, management address and advertised VLAN. Pages appear when advertisements arrive and expire with their advertised lifetime. |
| VLAN | Compare LLDP PVID and CDP native VLAN with up to four tag IDs observed in the last 120 seconds. An access port may deliver untagged traffic. |
| IPv4 / DHCP | Address, mask, gateway, DNS servers and granted lease duration. The local tests page also shows the DHCP server. |
| Local tests | Gateway echo response, mean latency, loss and a DNS reverse lookup of the gateway. **NO-PTR** means the resolver answered with no matching name. |
| Internet | Three pings each to Cloudflare (`1.1.1.1`) and Google (`8.8.8.8`), plus a verified Microsoft HTTPS request and an HTTP captive portal check. Tests repeat about once a minute. |
| IPv6 | Router-advertised prefix, SLAAC address and DHCPv6 address. These can be present independently. |
| Profile | PASS, FAIL or WAIT for configured expectations. WAIT means the device still needs evidence. |
| OT hints | Passive indicators for PROFINET, EtherCAT, GOOSE, Modbus TCP and EtherNet/IP. Port numbers alone cannot identify a protocol conclusively. |

**Interpreting mixed results.** On the bench the gateway ignored ping while both public addresses replied and Microsoft HTTPS passed. **CAPTIVE PORTAL** uses the [Windows HTTP connectivity probe](https://learn.microsoft.com/en-us/windows-server/networking/ncsi/ncsi-frequently-asked-questions). NONE means it received the expected response. POSSIBLE flags a redirect, a login requirement or unexpected content. A DNS error or timeout leaves portal status unknown. See the [Internet test notes](docs/development-image.md#internet-screen) for details.

## Hardware and wiring

- [Luckfox Lume T153](https://wiki.luckfox.com/Luckfox-Lume/Introduction/) with 128 MiB DDR3, 256 MiB SPI NAND and two Gigabit Ethernet ports.
- [Waveshare 2-inch ST7789VW LCD](https://www.waveshare.com/wiki/2inch_LCD_Module) driven directly over SPI1 in 240 × 320 portrait, RGB565. The original landscape left edge is at the top.
- Compatible PoE module for single-cable use. USB-C and a 3.3 V USB-TTL adapter for bench work.
- Optional FAT32 microSD card for profiles.

Disconnect power and unplug the serial adapter before wiring. Pin numbers below are physical positions on the 40-pin header. Check the [board drawing](https://wiki.luckfox.com/Luckfox-Lume/Pinout/) and the labels on the module.

### LCD

![LCD connections to the Lume header](docs/lcd-wiring.svg)

| LCD | Header pin | Function |
| --- | ---: | --- |
| VCC | 17 | 3.3 V |
| GND | 20 | Ground |
| DIN | 19 | PD12, SPI1 MOSI |
| CLK | 23 | PD11, SPI1 clock |
| CS | 24 | PD10, SPI1 CS0 |
| DC | 18 | PG14, command/data |
| RST | 22 | PG15, reset |
| BL | 11 | PD16, backlight |

Leave pin 21 (MISO) open and remove any SPI loopback jumper. UART8 shares pins 23 and 24 and stays disabled. The bench display worked at a requested 1 MHz. [LCD bring-up checks](docs/development-image.md#lcd-checks)

### Serial console

![UART0 to a USB-TTL adapter with VCC disconnected](docs/uart0-wiring.svg)

Use [UART0](https://wiki.luckfox.com/Luckfox%20Lume/Lume-pinout/UART/) at **115200 baud, 8N1**, with flow control off. Connect pin 6 to adapter GND, pin 8 to adapter RXD and pin 10 to adapter TXD. Use 3.3 V logic and leave adapter VCC disconnected.

## Build and test

The target runs Linux **5.10.198-ethergull** with a Buildroot **2026.11** BusyBox initramfs. The build uses the Luckfox kernel, BSP and board configuration directly with an ARMv7 hard-float musl toolchain. The C application draws to SPI without a desktop or display server.

Start with the [Debian host requirements and SDK revisions](docs/development-image.md#rebuild). Supply the three SDK trees under `build/sdk/` before building. The repository excludes the SDK, toolchain, generated images, SSH keys and board backups. The first build downloads pinned sources.

```sh
# From the repository root on a prepared host
scripts/build-lume.sh
scripts/test-userspace.sh
scripts/test-lcd.sh
tests/profiles.sh
tests/internet.sh
python3 tests/ram-transfer.py
(cd out && sha256sum -c SHA256SUMS)
```

If using locally unpacked dependencies under `build/deps`, run `source scripts/local-deps.sh` first. Output includes `zImage`, `lume.dtb`, `rootfs.cpio.gz` and `boot.img`.

**Do not flash `out/boot.img` as a full NAND image.** It is an Android v2 boot payload for the existing bootloader. It lacks partition data and early boot stages. Start with [RAM staging](docs/development-image.md#ram-staging). The [NAND bench record](docs/development-image.md#nand-installation) describes the original installation and recovery backup. Restoration remains untested.

### Standalone microSD

After building Linux, run `scripts/build-standalone-sd.sh` from the repository root. This requires util-linux, dosfstools and mtools. Verify with `sha256sum -c build/ethergull-sd.img.sha256`. The script only creates local files.

Write `build/ethergull-sd.img` as a whole-disk image to a spare card. Imaging replaces the partition table and existing data. The 256 MiB image includes the loader before the first partition and a 240 MiB FAT32 volume. Larger cards retain unused space. Boot with the card inserted. It defaults to Active.

For kernel updates on an already bootable card, replace `zImage`, `linux.dtb` and the optional FEL rehearsal tree `felsd.dtb` together from `build/sd/` and refresh the checksums. Preserve `ethergull.ini`. The loader reads the two payloads by short name. A damaged payload can stop the boot after the ROM has selected the card. Remove the card with power off to return to NAND.

### Serial test with factory U-Boot

After building, run `scripts/stage-sd.sh` to assemble the files in `build/sd/`. Copy them to the root of the first FAT32 partition. The generated `ethergull.ini` selects **Active**. Preserve your existing profile when updating the other files. The script uses `mkimage` from PATH or the unpacked SDK.

The bench NAND U-Boot reports `No MMC device available`. Its built-in FAT commands cannot reach `boot.scr`. The tested workaround uses a temporary read-only SDHC reader. Stop NAND U-Boot at its serial prompt and close the terminal before running these commands.

```sh
make -C bootloader sd
python3 scripts/read-sd.py --port /dev/ttyUSB0
```

The host sends only the reader. It loads `lume.dtb` and `zImage` from the card and returns to U-Boot. The host checks both RAM CRCs against the local build. After verification, reconnect the terminal and enter the printed commands. This one-time boot leaves saved settings unchanged. A file-only card still boots NAND on the next normal restart.

The separate `linux.dtb` is for the [direct Linux handoff](bootloader/README.md#phase-7-direct-linux-boot) without a firmware monitor. Copying the FAT files alone omits the first-stage loader.

### Update the application without rebooting

Use a trusted development network, USB-C power, USB-TTL and the non-PoE Ethernet jack. Start from a running EtherGull image with link up. Close other serial terminals. The host needs Python 3 with pyserial, OpenSSH and a route to the board.

```sh
scripts/build-dev-ssh.sh                 # Once after building the toolchain
python3 scripts/dev-connect.py           # Once per boot, defaults to /dev/ttyUSB0
scripts/dev-ssh 'uname -r'
scripts/dev-deploy.sh                    # Repeat after editing the LCD application
scripts/dev-ssh 'tail /run/ethergull.log'
```

The bootstrap pins the board's host key over serial and starts Dropbear on TCP 2222. Deployment verifies the new application and restarts the LCD service in RAM. Changes to the kernel, device tree or network scripts require a new image for persistent use. [Development access and rollback](docs/development-image.md#temporary-development-access)

## Next hardware checks

1. Exercise Silent, invalid-card and Development startup with physical microSD cards and check traffic on the wire.
2. Measure PoE negotiation, SD loading and first frame separately on repeated cold starts.
3. Validate recovery and repeated power removal before field deployment.

A consolidated summary screen, automatic fault explanations and saved field reports are planned. The current application presents individual diagnostic pages and keeps runtime logs in RAM.

## License

EtherGull's original software is licensed under [GPL-2.0-only](LICENSE) unless a file says otherwise. Third-party components retain their respective licenses. See [source provenance](docs/development-image.md#rebuild) for the kernel and board support code.
