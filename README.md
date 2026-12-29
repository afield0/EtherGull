# EtherGull

EtherGull is a handheld Ethernet tester built around the Luckfox Lume T153 and a 2-inch colour display. Plug it into a wall jack to check the negotiated link, identify the switch port, see which addresses the network assigns and test Internet access. The screen rotates automatically. No buttons, phone or configuration card are required for everyday use.

| Gigabit link | LLDP | CDP |
| --- | --- | --- |
| ![Link at 1000 Mbps with full duplex and zero errors](docs/link-preview.png) | ![LLDP switch name, port, PVID and management address](docs/lldp-preview.png) | ![CDP device ID, port, native VLAN and management address](docs/cdp-preview.png) |

*These previews use simulated network data.*

## Current status

**Working prototype.** The board boots from NAND and runs from RAM. The latest diagnostics ran on the physical board through a temporary development deployment. The complete Active-default image still needs its first boot test.

| Version | Verified on the bench |
| --- | --- |
| Installed NAND baseline | Two unattended USB-powered restarts, LCD startup, gigabit link and passive LLDP/CDP discovery. This version boots passive. |
| Live development build | Application updates over SSH, DHCPv4, SLAAC, DHCPv6, router advertisements, switch discovery, gateway and DNS checks, public pings and Microsoft HTTPS. Rebooting discards the RAM deployment. |
| Current source build | Builds an Active-default boot image. ARM userspace, frame rendering, packet decoding, profile parsing, probe handling, simulated serial transfer and image checks pass. Physical card selection and a complete boot of this image remain unverified. |

One observed startup took about **12 seconds to the first visible screen** and **16 seconds to Ethernet status**. USB-C startup felt faster than PoE. Those observations still need a timed comparison.

## Using the tester

Use one Ethernet cable at a time. With the compatible PoE module fitted, the PoE jack supplies both data and power. For bench development, use USB-C power and the **non-PoE jack** (`eth1`). Use one power source at a time, following the [Luckfox PoE guidance](https://wiki.luckfox.com/Luckfox%20Lume/Lume-pinout/POE/).

The following modes describe the current source build. The link page shows the mode, and an underline marks the displayed port. Green means carrier is present, amber means no carrier and grey means the interface is unavailable. With a link up, available pages rotate every five seconds.

| Mode | Network behaviour |
| --- | --- |
| **Active** | Default without a card. Requests an IPv4 lease, enables IPv6 and runs local and Internet checks. Uses one port, preferring `eth1` when both are connected at selection time. |
| **Silent** | Negotiates link and listens for traffic. Suppresses DHCP, IPv6 configuration, ping, DNS and web requests. |
| **Development** | Uses `eth1` for active tests. The serial bootstrap enables temporary key-only SSH access. |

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

| Page | What to look for |
| --- | --- |
| Link and health | Speed, duplex, autonegotiation, RX/TX errors, link drops, stable time and recent error rate. The current PHY driver lacks cable-pair testing. |
| LLDP and CDP | Switch name, port ID, management address and advertised VLAN. Pages appear when advertisements arrive and expire with their advertised lifetime. |
| VLAN | Compare LLDP PVID and CDP native VLAN with up to four tag IDs observed in the last 120 seconds. An access port may deliver untagged traffic. |
| IPv4 / DHCP | Address, mask, gateway, DNS servers and granted lease duration. The local tests page also shows the DHCP server. |
| Local tests | Gateway echo response, mean latency, loss and a DNS reverse lookup of the gateway. **NO-PTR** means the resolver answered with no matching name. |
| Internet | Three pings each to Cloudflare (`1.1.1.1`) and Google (`8.8.8.8`), plus two Microsoft HTTPS results. Tests repeat about once a minute. |
| IPv6 | Router-advertised prefix, SLAAC address and DHCPv6 address. These can be present independently. |
| Profile | PASS, FAIL or WAIT for configured expectations. WAIT means the device still needs evidence. |
| OT hints | Passive indicators for PROFINET, EtherCAT, GOOSE, Modbus TCP and EtherNet/IP. Port numbers alone cannot identify a protocol conclusively. |

**Interpreting mixed results.** On the bench the gateway ignored ping while both public addresses replied and Microsoft HTTPS passed. The separate NCSI HTTPS check reported **CERT**. Microsoft documents its [Windows connectivity probe](https://learn.microsoft.com/en-us/windows-server/networking/ncsi/ncsi-frequently-asked-questions) over HTTP. EtherGull explicitly tries HTTPS and rejects certificate mismatches. The [Internet test notes](docs/development-image.md#internet-screen) explain the endpoints, time synchronisation and error codes.

## Hardware and wiring

- [Luckfox Lume T153](https://wiki.luckfox.com/Luckfox-Lume/Introduction/) with 128 MiB DDR3, 256 MiB SPI NAND and two Gigabit Ethernet ports.
- [Waveshare 2-inch ST7789VW LCD](https://www.waveshare.com/wiki/2inch_LCD_Module) driven directly over SPI1 in 320 × 240 landscape, RGB565.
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

1. Boot the full Active-default candidate from RAM. Exercise no-card, Silent, invalid-card and Development startup, checking traffic on the wire.
2. Measure cold starts on USB-C and PoE, including time to first frame and first usable network result.
3. Validate recovery and repeated power removal before promoting a new NAND build.

A consolidated summary screen, automatic fault explanations and saved field reports are planned. The current application presents individual diagnostic pages and keeps runtime logs in RAM.

## License

EtherGull's original software is licensed under [GPL-2.0-only](LICENSE) unless a file says otherwise. Third-party components retain their respective licenses. See [source provenance](docs/development-image.md#rebuild) for the kernel and board support code.
