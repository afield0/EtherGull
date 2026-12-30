# EtherGull

**A handheld Gigabit Ethernet tester for the Luckfox Lume.** Plug it into a wall jack to see the negotiated speed and duplex, find the switch and port via LLDP or CDP, and check the VLAN, DHCP lease and Internet connection.

The 2-inch portrait display cycles through results automatically. With the PoE module fitted, one cable supplies power and data. Active mode works without a card. For passive monitoring, select Silent mode in [`ethergull.ini`](firmware/ethergull.ini) and verify the badge before connecting.

[Use the tester](#using-the-tester) · [Generate ethergull.ini](https://afield0.github.io/EtherGull/) · [Wire the display](#hardware-and-wiring) · [Build EtherGull](#build-and-test) · [GPL bootloader and Linux 6.18](#luckfox-lume-gpl-bootloader-and-linux-618)

| Gigabit link | LLDP | CDP |
| --- | --- | --- |
| ![Link at 1000 Mbps with full duplex and zero errors](docs/link-preview.png) | ![LLDP switch name, port, PVID and management address](docs/lldp-preview.png) | ![CDP device ID, port, native VLAN and management address](docs/cdp-preview.png) |

*The 240 × 320 previews use the firmware renderer with simulated network data. The header shows the build ID and a short boot label.*

## Luckfox Lume GPL bootloader and Linux 6.18

EtherGull also includes a board support project for the **Luckfox Lume (Allwinner T153)**. We’ve booted **Linux 6.18.71** on all four ARM Cortex-A7 cores from a standalone microSD card and over USB FEL. You can try the port without changing factory NAND.

- **[GPL-2.0-only bootloader](bootloader/)** — The BootROM loads a 64 KiB first stage that trains DDR3, reads microSD or SPI NAND and jumps directly to Linux. It runs without the proprietary Luckfox Boot0, OP-TEE or U-Boot. [Linux starts the secondary cores](bootloader/lume_smp.h).
- **[Linux 6.18 board support](experimental/lume/README.md)** — The port uses the upstream kernel with a [Lume device tree](experimental/lume/lume.dts), [board-specific I/O setup](experimental/lume/io.h) and a [SPI FIFO reset fix](experimental/lume/spi-reset.patch). The 6.18 card runs four cores at 1,008 MHz with 480 MHz DDR3. [933 MHz calibration](bootloader/README.md#automatic-calibration-on-the-618-sd-images) remains experimental after intermittent copy errors under load.

**Try it on microSD.** Follow the [build instructions](#build-and-test) and use [the standalone splash card](#standalone-microsd) from `build/ethergull-splash-sd.img`. The lab image provides a root serial shell and runs active network tests by default. Use a trusted bench. Power off and remove the card to return to the installed system.

**What’s been tested.** The PoE jack negotiated gigabit full duplex and passed DHCP, IPv6, switch discovery and Internet checks. After 9 hours 50 minutes on a 6.18 development build, the display was still refreshing, all four cores were online and the Ethernet counters showed zero link drops or packet errors. Both jacks negotiated gigabit. With PoE supplying power, port 2 passed [six direct-cable scenarios](tests/bench/) and [live Internet checks](tests/bench/README.md#optional-public-internet-test) through a PC. Both public pings had zero loss and Microsoft HTTPS passed.

**NAND status.** The bench Lume has [Linux 6.18.71 in NAND](experimental/lume/README.md#nand-compatibility-and-recovery) with two GPL loader copies. All [50 cold boots](experimental/lume/README.md#port-selection-build) with no card passed on the port-selection build. Median time from the first DDR message was **2.80 seconds** to the link screen and **5.87 seconds** to carrier. The [factory boot comparison](#free-bootloader-performance) below measures Linux 5.10 on both paths.

## Using the tester

With the compatible PoE module fitted, the PoE jack (`eth0`) supplies both data and power. To keep PoE power while testing only the **second jack** (`eth1`), use the [bench profile](tests/bench/ethergull.ini) with the current firmware. Use one power source at a time, following the [Luckfox PoE guidance](https://wiki.luckfox.com/Luckfox%20Lume/Lume-pinout/POE/).

The following modes describe the current source build. The link page shows the mode, and an underline marks the displayed port. Green means carrier is present, amber means no carrier and grey means the interface is unavailable. With a link up, available pages rotate every five seconds by default. [Change screen timings](#screen-rotation) in the card profile.

| Mode | Network behaviour |
| --- | --- |
| **Active** | Default without a card. Requests an IPv4 lease, enables IPv6 and runs local and Internet checks. Uses one enabled port, preferring `eth1` when both have carrier at selection time. It stays on that port until carrier drops. A DHCP failure alone does not switch ports. |
| **Silent** | Negotiates link and listens for traffic. Suppresses DHCP, IPv6 configuration, ping, DNS and web requests. |
| **Development** | Uses `eth1` for active tests. The serial bootstrap enables temporary key-only SSH access. |

### Boot paths and the LCD header

Each page shows the application build at left and a short boot label at right. The first line of `/run/ethergull.log` keeps the full loader and kernel route.

| LCD | Meaning | Routes in the log |
| --- | --- | --- |
| `SD` | Standalone card or factory SD boot | `SD / SD`, `U-BOOT / SD` |
| `NAND` | Installed system | `NAND / NAND`, `U-BOOT / NAND` |
| `DEV` | SD override, RAM or USB recovery | `NAND / SD`, `U-BOOT / RAM`, `FEL / USB`, `FEL / SD` |
| `UNKNOWN` | Missing, ambiguous or unrecognized boot tag | `UNKNOWN` |

A versioned card shows its release and the first eight characters of the Git revision. The 6.18 development image shows `6.18` and an eight-digit source ID derived from `src/` and `firmware/`. Compare that ID with the output of `scripts/firmware-version.sh`. The boot label comes from the kernel command line, independently of the card profile.

For development with the [free NAND loader](bootloader/README.md#boot0-installation), put a single `EGDEV.BIN` in the first FAT32 partition's root. A normal technician card can hold just `ethergull.ini`. A card with its own boot sector takes precedence on this board, so keep standalone cards separate. Factory U-Boot cannot select `EGDEV.BIN` by itself.

### Ethernet addresses

Before link negotiation, [eg-port-macs](firmware/overlay/usr/bin/eg-port-macs) derives a pair of locally administered unicast addresses from the public T153 chip ID. The final bit distinguishes the two ports. The first upgrade can change DHCP leases and any address-based reservations. If the ID is unavailable, the firmware logs a warning to `/run/ethernet.log` and checks the driver addresses for duplicates. In that case addresses can change between boots.

### Configure a microSD card

[Open the configuration tool](https://afield0.github.io/EtherGull/) to select the operating mode, enabled ports and network checks. It starts in **Active** mode and generates `ethergull.ini` locally in your browser. For offline use, download [the standalone HTML file](site/index.html). The [sample INI](firmware/ethergull.ini) selects **Silent**.

Save `ethergull.ini` at the root of the first FAT32 partition, replacing any existing profile. Insert the card before power-up. The firmware mounts it read-only, parses the file once and unmounts it.

**For networks that prohibit active tests**, first power the device over USB-C with Ethernet disconnected and verify the **SILENT** badge. A detected card with missing or invalid settings selects Silent and shows **SD ERR**. An undetected card looks like no card and selects Active. Verify card handling before relying on a PoE-only start on a restricted network.

Both ports default to enabled. Set either to `no` to keep that interface down. The LCD shows **OFF**. Older images reject the new keys. For power on the PoE jack and data on port 2 only, use the following settings.

```ini
mode=active
eth0=no
eth1=yes
```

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

### Screen rotation

In firmware newer than RC1, set each screen to **1–60 whole seconds** or **0** to hide it. Omitted screens use five seconds. For example, add these lines to a valid `ethergull.ini` to hold Link Health longer and hide OT hints.

```ini
screen_link=3
screen_health=10
screen_ot=0
```

The [sample profile](firmware/ethergull.ini) lists all 12 settings in display order. The [offline configurator](site/index.html) writes only overrides. RC1 rejects these new keys and enters Silent mode with **SD ERR**.

Hiding a page leaves its network tests and listening behavior unchanged. Pages still need the relevant data or port. Link is the fallback with no carrier or no eligible screens. Reboot after changing the file.

![Link Health preview with two healthy receivers, zero errors and 124 seconds of uptime](docs/health-preview.png)

**Reading Link Health.** Local RX describes the Lume receiver. Remote RX is the partner's report. Both and the idle error count require a negotiated gigabit link. `N/A` indicates a lower speed and `--` means the status could not be verified. The idle counter is a snapshot that saturates at `255+`. CRC errors and carrier drops are interface totals since initialization. Up time starts when the display observes carrier. A clean sample cannot certify a cable.

### Reading the display

| IPv4 lease | Internet tests | Profile checks |
| --- | --- | --- |
| ![DHCP lease for 192.0.2.42 with gateway and DNS servers](docs/address-preview.png) | ![Cloudflare and Google respond with zero loss, Microsoft HTTPS passes and no captive portal is detected](docs/internet-preview.png) | ![Speed, VLAN 78 and gateway match the configured profile](docs/profile-preview.png) |

*These simulated results show Active mode on ETH1. Run [scripts/lcd-previews.sh](scripts/lcd-previews.sh) with a native C compiler and FFmpeg to regenerate all seven previews.*

| Page | What to look for |
| --- | --- |
| Link | Speed, duplex, autonegotiation, both local MAC addresses and RX/TX errors. |
| Link Health | Receiver status, idle errors, CRC errors, carrier drops and link uptime. |
| System | Stable time, observed drops, recent error rate, configuration source and [CPU and DDR temperatures](experimental/lume/README.md#temperature-monitoring). |
| LLDP and CDP | Switch name, port ID, management address and advertised VLAN. Pages appear when advertisements arrive and expire with their advertised lifetime. |
| VLAN | Compare LLDP PVID and CDP native VLAN with up to four tag IDs observed in the last 120 seconds. An access port may deliver untagged traffic. |
| IPv4 / DHCP | Address, mask, gateway, DNS servers and granted lease duration. The local tests page also shows the DHCP server. |
| Local tests | Gateway echo response, mean latency, loss and a DNS reverse lookup of the gateway. **NO-PTR** means the resolver answered with no matching name. |
| Internet | Three pings each to Cloudflare (`1.1.1.1`) and Google (`8.8.8.8`), plus a verified Microsoft HTTPS request and an HTTP captive portal check. Tests repeat about once a minute. |
| IPv6 | Router-advertised prefix, SLAAC address and DHCPv6 address. These can be present independently. |
| Profile | PASS, FAIL or WAIT for configured expectations. WAIT means the device still needs evidence. |
| OT hints | Passive indicators for PROFINET, EtherCAT, GOOSE, Modbus TCP and EtherNet/IP. Port numbers alone cannot identify a protocol conclusively. |

**Interpreting mixed results.** On the bench the gateway ignored ping while both public addresses replied and Microsoft HTTPS passed. **CAPTIVE PORTAL** uses the [Windows HTTP connectivity probe](https://learn.microsoft.com/en-us/windows-server/networking/ncsi/ncsi-frequently-asked-questions). NONE means it received the expected response. POSSIBLE flags a redirect, a login requirement or unexpected content. A DNS error or timeout leaves portal status unknown. See the [Internet test notes](docs/development-image.md#internet-screen) for details.

## Free bootloader performance

The [E907 splash](experimental/splash/README.md) draws the EtherGull logo while the ARM cores load Linux. With [25 MHz SD reads, LZ4 and earlier LCD startup](bootloader/README.md#clock-and-storage-trials), three 6.18.71 SD cold boots reached the link screen in **3.08–3.09 seconds** and carrier in **6.08–6.16 seconds**, starting at the first DDR message.

**Earlier benchmarks.** Across three [NAND cold starts](docs/development-image.md#nand-splash) with Linux 5.10, estimated first light was **1.02 seconds** and the complete link screen arrived in **3.54–3.56 seconds**. On the standalone 6.18 development card, the estimated first light was **1.45 seconds** and the complete link screen arrived in **3.44–3.45 seconds** over six PoE cold starts. The timer starts at the first DDR message, after PoE negotiation. These measurements predate automatic DDR calibration. The NAND comparison below predates the splash.

**EtherGull handed off to Linux in 1.14 seconds, down from 3.33 seconds with the factory boot chain.** On the same Luckfox Lume T153, the LCD backlight came on 2.14 seconds earlier and gigabit link arrived 2.09 seconds earlier.

![NAND restart comparison. Factory versus EtherGull time to Linux was 3.33 vs 1.14 seconds, backlight 5.95 vs 3.81 seconds, and Ethernet carrier 8.84 vs 6.75 seconds.](docs/nand-boot-comparison.svg)

| NAND boot path | Luckfox factory chain | EtherGull free loader |
| --- | --- | --- |
| After the chip’s BootROM | Proprietary Boot0, OP-TEE and U-Boot | [64 KiB GPL-2.0-only first stage](bootloader/) directly to Linux |
| DDR3 setup | Factory initialization code | [GPL calibration](bootloader/ddr_cal.h), board-specific record validation and memory checks at 480 and 933 MHz |
| Starting all four cores | Linux calls the factory PSCI firmware | Linux starts the other cores through the [native T153 driver](bootloader/lume_smp.h) |
| Development card | The tested U-Boot reported no MMC device | Checks FAT32 for `EGDEV.BIN` and falls back to the installed kernel |
| Best fit | Factory evaluation, U-Boot console and firmware services | Dedicated tester, SD development and [one-shot USB recovery](bootloader/README.md#one-shot-fel-command) |

The proprietary component here is the factory Boot0 stage. U-Boot and OP-TEE are open-source projects. EtherGull skips both on its direct boot path. Its native CPU support covers startup only. It does not provide a resident secure monitor, CPU hotplug or suspend.

**How we measured.** One [factory restart](docs/development-image.md#production-build-27-and-free-nand-migration) used DEV D0C35A4C. The EtherGull results average [two installed NAND restarts](docs/development-image.md#ddr-selector-upgrade) using DEV 6BB14155. Both builds used Linux 5.10.198 with four cores and the same console log level. The builds differed, so these are whole-system results. The [serial timer](bootloader/README.md#comparing-serial-boot-milestones) starts at the first Boot0 or DDR banner, excluding power delivery and BootROM time. Backlight follows the first frame transfer. Ethernet link means carrier, before DHCP.

### Where the two seconds went

The previous free NAND loader reached Linux in [3.18 seconds](bootloader/README.md#profiling-the-installed-loader). DDR training took just 0.22 seconds. The expensive work was reading, checking and unpacking the kernel while the loader ran from uncached SRAM.

The [optimized loader](bootloader/ddr_selector.c) copies the media reader into verified DDR and runs it with a cacheable stack. That puts the CRC lookup table in cached memory. On the installed board, NAND mapping finished at **0.38 s**, the payload read finished at **1.01 s**, and the loader handed control to Linux at **1.14 s**. Both DDR checks remain enabled.

**[Try the free loader on microSD](#standalone-microsd)** without changing NAND. The [NAND installer](bootloader/README.md#boot0-installation) is experimental and specific to the bench board’s layout.

<details>
<summary>Earlier storage experiments and cold-start measurements</summary>

![Cache off and on at fixed CPU and DDR speeds. Quad NAND went from 6.99 to 1.76 seconds and microSD from 7.37 to 2.17 seconds.](docs/bootloader-timing.svg)

These [RAM experiments](bootloader/README.md#ram-caching-and-media-benchmarks) timed individual changes in USB FEL recovery. They cover kernel and device tree staging, excluding DDR initialization, USB readback and Linux startup.

| Improvement | What changed on the bench |
| --- | --- |
| [SD and NAND readers](bootloader/README.md#read-only-nand-verification) | Four-bit, multi-sector SD reads and larger NAND transfers helped cut selection and staging from 19.07 to 8.80 s on SD and 42.85 to 10.55 s on NAND. |
| [Quad SPI](bootloader/README.md#read-only-spi-nand-timing-experiment) | At 24 MHz, four data lines reduced the NAND data read from 5.10 to 2.82 s. |
| [SPI clock and DMA](bootloader/README.md#quad-spi-clock-and-dma-trials) | With caching and 933 MHz DDR3, increasing SPI0 from 24 to 100 MHz cut NAND staging from 1.754 to **0.901 s**. DMA took 0.920 s at 100 MHz. |
| [CPU clock](bootloader/README.md#cpu-pll-experiment-in-fel) | Restoring the factory 1,008 MHz CPU speed reduced the uncached quad NAND benchmark from 8.15 to 7.10 s. |
| [DDR3 training](bootloader/README.md#two-stage-ddr3-initialization) | At 933 MHz, all 128 MiB passed two memory patterns. Compared with 480 MHz DDR3, cached SD loading fell from 2.17 to 2.03 s and cached NAND loading improved by 4 ms. |

The earlier free NAND loader took about 6–7 seconds on USB-C and 10–11 seconds on PoE from power connection to the visible screen. The original standalone card took about 28–30 seconds on PoE. These operator observations predate the optimized builds. An earlier 5.10 standalone card reached backlight at 7.35 seconds and carrier at 10.27 seconds on a software restart.

</details>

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

Leave pin 21 (MISO) open and remove any SPI loopback jumper. UART8 shares pins 23 and 24 and stays disabled. The application uses a requested 1 MHz. The optional E907 splash uses 6 MHz on NAND. [LCD bring-up checks](docs/development-image.md#lcd-checks)

### Serial console

![UART0 to a USB-TTL adapter with VCC disconnected](docs/uart0-wiring.svg)

Use [UART0](https://wiki.luckfox.com/Luckfox%20Lume/Lume-pinout/UART/) at **115200 baud, 8N1**, with flow control off. Connect pin 6 to adapter GND, pin 8 to adapter RXD and pin 10 to adapter TXD. Use 3.3 V logic and leave adapter VCC disconnected.

## Build and test

The default build uses **upstream Linux 6.18.71, Buildroot 2026.11 and the GPL bootloader**. It builds the ARM userspace, the E907 splash firmware, a standalone microSD image and NAND candidates without the Luckfox SDK, extracted board files, a previous firmware build or a connected board.

On Debian 13 x86-64, start from a checkout in a directory without spaces. Install the host tools and run the build as a regular user.

```sh
sudo apt install build-essential bash bc bison ca-certificates cpio curl file flex git gzip \
  libelf-dev libssl-dev lz4 m4 patch perl python3 rsync tar unzip wget xz-utils bzip2 \
  device-tree-compiler dosfstools fdisk mtools gcc-riscv64-unknown-elf binutils-riscv64-unknown-elf
scripts/build-lume.sh
(cd build && sha256sum -c SHA256SUMS-6.18)
```

The first build downloads pinned source archives and the Bootlin ARMv7 hard-float musl toolchain. The HTTPS client uses the Debian host's enabled Mozilla root certificates. For a complete offline test of the built images, install the additional test tools.

```sh
sudo apt install qemu-user python3-unicorn openssh-client
scripts/test-lume.sh
```

| Output under `build/` | Purpose |
| --- | --- |
| `ethergull-splash-sd.img` | Complete 256 MiB standalone card image with the portrait splash |
| `splash/ddr-card.bin` | GPL bootloader already embedded in the card image |
| `upstream/images/fast/EGLAB.BIN` | SD kernel bundle, named `EGSPLASH.BIN` on the splash card |
| `upstream/images/fast/nand-candidate.bin` | Logical EG01 boot volume payload for compatible NAND installations |
| `upstream-nand/ddr-selector.bin` | Experimental GPL NAND loader for EG01 bundles |

**Do not write either NAND file as a raw flash image.** The new selector accepts EtherGull EG01 bundles and omits Android boot image compatibility. See the [6.18 notes](experimental/lume/README.md) and [release checklist](docs/release-checklist.md). The image includes a root serial shell. [SSH access](experimental/lume/README.md#ssh-from-a-card) requires a public key on the card.

### Optional factory bootloader evaluation

The separate [legacy Linux 5.10.198 build](docs/development-image.md#rebuild) still needs the Luckfox sources. Only use `scripts/build-legacy.sh` for that workflow. It produces the original `out/boot.img` Android payload, `build/EGDEV.BIN` and related 5.10 artifacts. Keep factory backups before any NAND work.

**Do not flash `out/boot.img` as a full NAND image.** It is an Android v2 boot payload for the existing bootloader. It lacks partition data and early boot stages. Start with [RAM staging](docs/development-image.md#ram-staging). The [NAND bench record](docs/development-image.md#nand-installation) describes the original installation and recovery backup. Restoration remains untested.

### Standalone microSD

For the 6.18 development card with early LCD startup, follow the [splash build instructions](experimental/splash/README.md#standalone-sd). Run `scripts/build-lume.sh`. This produces `build/ethergull-splash-sd.img`. The loader reads `EGSPLASH.BIN` from the FAT root.

For the original 5.10 card, run `scripts/build-legacy.sh` first and use util-linux, dosfstools and mtools to create a standalone card image locally.

```sh
scripts/build-standalone-sd.sh --fast
sha256sum -c build/ethergull-fast-sd.img.sha256
```

Write `build/ethergull-fast-sd.img` as a whole-disk image to a spare card. **Imaging replaces the partition table and existing data.** The 256 MiB image includes the loader before the first partition and a 240 MiB FAT32 volume. Larger cards retain unused space. Boot with the card inserted. It defaults to Active.

For subsequent updates, preserve `ethergull.ini` and use the file that matches your loader.

| Boot path | Files to copy to the FAT32 root |
| --- | --- |
| Linux 6.18 splash card (default build) | Copy `build/upstream/images/fast/EGLAB.BIN` as `EGSPLASH.BIN` |
| Linux 6.18 lab card (`--lab`) | Copy `build/upstream/images/fast/EGLAB.BIN` as `EGLAB.BIN` |
| Fast standalone card (`--fast`) | Copy `build/fast-sd.bin` as `EGDEV.BIN` |
| Free NAND loader with a data-only card | For 6.18, copy `build/upstream/images/fast/EGLAB.BIN` as `EGDEV.BIN`. For the legacy build use `build/EGDEV.BIN`. |
| Original standalone card (omit `--fast`) | Copy `zImage` and `linux.dtb` together from `build/sd/` |

Refresh the checksums after updating files. A damaged standalone card can stop boot before NAND selection. Power off and remove it to return to the installed system.

For unattended bench development, [build a persistent FEL card](bootloader/README.md#persistent-fel-development-card). With this card inserted the board waits for a USB launch on every reset. The host can time an SD read or upload the kernel directly to RAM. Remove the card with power off to resume NAND boot.

### Serial test with factory U-Boot

After the legacy build, run `scripts/stage-sd.sh` to assemble the files in `build/sd/`. Copy them to the root of the first FAT32 partition. The generated `ethergull.ini` selects **Active**. Preserve your existing profile when updating the other files. Install `u-boot-tools` for `mkimage`.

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

See [card candidate builds and component notices](docs/card-release.md) for packaging and verification.

## Next hardware checks

1. Exercise Silent, invalid-card and Development startup with physical microSD cards and check traffic on the wire.
2. Repeat the boot and profile checks with the versioned microSD candidate, then test a second board if available.
3. Validate recovery and repeated power removal before field deployment.

A consolidated summary screen, automatic fault explanations and saved field reports are planned. The current application presents individual diagnostic pages and keeps runtime logs in RAM.

## License

EtherGull's original software is licensed under [GPL-2.0-only](LICENSE) unless a file says otherwise. Third-party components retain their respective licenses. See [source provenance](docs/development-image.md#rebuild) for the kernel and board support code.
