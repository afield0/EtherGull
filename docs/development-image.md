# EtherGull development image

The independent build creates `out/boot.img` for testing with an existing Lume bootloader. It is an Android v2 boot payload containing an ARM zImage with an embedded initramfs and a separate device tree. It has no partition table, Boot0, FES1, OP-TEE, U-Boot or coprocessor firmware. **Do not use it as a full NAND image in OpenixSuit.** The original RAM build booted through U-Boot’s `bootz` command. The revised LCD build also booted with `bootz`. The archived Android container supports the factory U-Boot `bootm` path. The bench installation now uses EG01.

## NAND installation

### NAND splash

The bench Lume runs Linux 5.10.198-ethergull DEV 9ACF343D from NAND. The [E907 firmware](../experimental/splash/README.md#nand-timing-and-compatibility) draws the portrait logo at 6 MHz while the ARM loads Linux. The link screen takes over at 1 MHz. The development card runs Linux 6.18 independently.

Three PoE cold starts used the installed loader and UBI payload. The card stayed inserted with its BootROM header disabled and `EGDEV.BIN` temporarily renamed. All three logs showed an SD retry, NAND selection, completed E907 frame, Linux takeover and carrier. Times start at the first DDR banner and exclude PoE negotiation and BootROM.

| Milestone | Seconds |
| --- | ---: |
| Estimated logo backlight | 1.022–1.023 |
| Linux handoff | 1.191–1.193 |
| Complete link frame | 3.543–3.555 |
| Ethernet carrier | 6.554–6.566 |

The backlight estimate uses the E907 launch marker and cycle count at nominal 600 MHz. Serial output cannot verify panel colors. The final NAND run reported four CPUs online, `ethergull_splash=1` and a passing Internet check.

Both Boot0 copies were updated in order 1, 0. The other six blocks stayed intact. The full Boot0 partition readback matched `2b52a3dd0b9642b8e6e0da5b8880ac5a0fbac6108c83ce996f7a356b8ef59ae9`. The archive `splash-3eb2bbdd` contains the matching selector and 9,165,043-byte route 2 bundle. The full padded UBI boot volume readback matched `2271ffedcd145e547cc47f07818be00491c302de417eb7e90daf976c9fb63c77`. Both UBI health flags were clear. Keep the previous production archive for rollback and factory loader evaluation.

### DDR selector upgrade

Both Boot0 slots on the bench board were upgraded in order 1, 0. The archived 64 KiB loader in `production-eded96c3/ddr-selector.bin` has SHA-256 `99b0ec733cd06263ba9d3b1fe55774eed28ed8e3d54e693e93931ddba42c78d6`. It accepts both the build 27 image and the new DEV 6BB14155 image with all four CPUs. Both programmed blocks matched the expected padded SHA-256 `a836b6972031dc19be7c49a7323e76247761400de851532f41d7e73522ec3533`. Each operation preserved the other seven physical blocks. See the [upgrade procedure](../bootloader/README.md#upgrading-the-installed-pair).

The temporary maintenance kernel ran from RAM with CPU frequency scaling and address management probes skipped because they depend on monitor services unavailable at direct boot. The maintenance tool compared the entire previous boot volume to the archived image plus erased padding. Only the unmounted UBI volume `boot` at `/dev/ubi0_4` was updated. Its 9,146,368-byte payload matched SHA-256 `eded96c3f5874d83a6adfa73c142952cda1b4e2aa4caaaa796a8bcf345c6c6da`. Full 10,158,080-byte readback including padding matched `515b4e327fba45290888fd08b745d94db30a96cee7c4db12304d76ace9489bea`. Both UBI status flags were zero. The Boot0 partition hash was unchanged during the volume update.

| Seconds from the first DDR message | After installation | After USB recovery |
| --- | ---: | ---: |
| Linux handoff | 1.144 | 1.145 |
| LCD process | 2.254 | 2.244 |
| Backlight | 3.814 | 3.804 |
| Ethernet carrier | 6.746 | 6.746 |

Both runs were software restarts with the card out. Linux reported `DEV 6BB14155` and `NAND / NAND`, all four cores, distinct port MACs, 1000 Mb/s full duplex on eth1 and a DHCPv4 lease. The installed LCD, recovery command, network script and DHCP lease hook matched the archived initramfs. Power-on timing for this version remains unmeasured.

### Production build 27 and free NAND migration

DEV D0C35A4C uses loglevel 4 for normal SD and NAND boots. FEL diagnostic launches retain verbose output. The Lume’s `sunxi_serial` was all zeros on direct boot. Before either port comes up the firmware reads the four public chip-ID words identified by the device tree, hashes their canonical hex representation with an EtherGull prefix and assigns a locally administered unicast pair. The same pair was computed on the free-loader session and observed on factory RAM and NAND boots.

The 9,146,368-byte Android payload SHA-256 is `c2c4bf7084b2b2dcedc0c15627fb9568fbbe0ba15cd1287ce5a002627556b2d1`. It passed RAM boot before the UBI volume update. Readback matched every byte, with payload CRC32 `cf519aba` and padded volume CRC32 `e31e92a8`. The factory restart measured 3.330 s to kernel handoff, 5.946 s to backlight and 8.836 s to carrier from Boot0. Four cores, gigabit Ethernet, DHCPv4, LLDP and CDP passed.

The [separate Boot0 migration](../bootloader/README.md#boot0-installation) replaced blocks 1 then 0 with a 64 KiB free loader. Readback verified the six remaining factory copies and the two new blocks. Local reference files are in `recovery/nand-lume-BOARD/production-c2c4bf70/`. Keep these files for recovery even after building a new development kernel.

#### Autonomous NAND cold start

The serial capture `build/free-nand-cold-27.log` recorded both DDR training passes, NAND mapping, `NAND / NAND`, direct Linux entry and login. The first UART message was `DDR3 start`. No FEL launch, factory Boot0 or U-Boot appeared.

| Milestone | Seconds from first DDR message |
| --- | ---: |
| Kernel handoff | 3.176 |
| LCD service | 4.287 |
| Login | 4.463 |
| Ethernet interfaces present | 5.650 |
| Backlight after first frame | 5.839 |
| Ethernet carrier | 8.539 |

The operator reported about 6–7 s on USB-C and 10–11 s on PoE from connecting power to the screen. There was no separate PoE UART capture. The live USB-powered board reported `NAND / NAND`, loglevel 4, a 24 MHz physical timer and all four CPUs online by kernel time 0.028847 s. Both MAC addresses matched the earlier factory RAM and NAND boots. The non-PoE port negotiated gigabit and received IPv4, LLDP and CDP.

### Earlier four-core production image on factory NAND

On 2026-12-29 the Lume booted DEV 28B3BA85 with Linux 5.10.198-ethergull build 25. At the time of that test the factory Boot0, U-Boot, PSCI firmware and saved environment were in place. The application reports `U-BOOT / NAND`. Linux reported CPUs 0–3 online, distinct Ethernet addresses, gigabit on eth1, DHCPv4 and live LLDP and CDP. The LCD executable matched the build on all three starts.

The 9,146,368-byte Android image has SHA-256 `385d0f667193aef8b111436f3a6a9da35f3615b255e43fd7bdd929f0d83cb41f`. A temporary fastboot USB download into RAM took 0.59 s. U-Boot verified the CRC32 at both the transfer and launch addresses before the RAM boot. After that passed, the image was restaged and the previous volume CRC32 matched `33b0e723`. Only UBI volume 4 (`boot`) was updated. A full readback matched the payload byte for byte. Payload CRC32 was `07b3835f` and the 10,158,080-byte volume including padding measured `1ad99006`. Corruption and update flags were clear. The local reference is `recovery/nand-lume-BOARD/production-385d0f66/boot.img`.

| USB-C start | Linux handoff | LCD process | Login | Backlight | Carrier |
| --- | ---: | ---: | ---: | ---: | ---: |
| U-Boot reset | 2.946 s | 4.011 s | 4.174 s | 5.561 s | 8.451 s |
| Linux restart | 3.338 s | 4.393 s | 4.556 s | 5.942 s | 8.843 s |
| Power cycle | 3.294 s | 4.359 s | 4.523 s | 5.908 s | 8.799 s |

The host timed UART markers from the first Boot0 banner with the card removed. Backlight marks the GPIO action after the first frame transfer. The interval between connecting power and the first banner and the optical response of the display are unmeasured. Local captures are `build/production-nand-{1,2,cold}.log`.

### Earlier Active image and boot timing

The previous Active payload is 9,144,320 bytes, SHA-256 `8bf81d3c92292679943d36ed64db7b301a52c31a3ac1db782858a09cb2b1aad9`. The LCD service now starts alongside the Ethernet module and checks its PID before starting again. The boot header appends `loglevel=4` to reduce console traffic. Both PHYs use 100 ms reset assertion with 150 ms recovery. SPI1 stays at 1 MHz.

The Android image booted from RAM through U-Boot before installation. Its first HTTP portal request timed out and the repeat returned NONE. After restaging by XMODEM at 115200, U-Boot verified the previous volume CRC32 (`d7ce5553`) and incoming payload CRC32 (`6f58af2a`). Only the named UBI volume `boot` was updated with `ubi write`. The readback matched all 9,144,320 bytes using `cmp.b`. Full volume CRC32 was `33b0e723`, including erased padding. Corruption and update flags were both zero. The factory boot stages and environment were retained.

Host timestamps below are seconds from receipt of the first Boot0 banner. The passive link marker came from the kernel. The Active marker came from the application's first carrier observation. Backlight marks the GPIO operation after the initial frame transfer. These software restarts do not measure cold power-on or optical response.

| USB-C run | App launch | Backlight | Gigabit link |
| --- | ---: | ---: | ---: |
| Earlier passive baseline | 5.516 | — | 12.068 |
| Active, reset from U-Boot | 4.406 | 5.954 | 8.846 |
| Active, Linux restart | 4.409 | 5.958 | 8.859 |

Both NAND runs selected Active without a card. Each launched one LCD process from the tested binary, negotiated 1000 Mb/s full duplex on eth1, obtained DHCPv4 and DHCPv6 leases and reported zero loss to both public targets, portal NONE and HTTPS PASS. The gateway ignored ping and DNS returned NO-PTR. LLDP and CDP advertisements were received. The local logs are `build/baseline-boot.log`, `build/opt-ram.log` and `build/active-nand-{1,2}.log`.

### Original passive installation

On 2026-12-28 the Lume booted EtherGull twice from SPI NAND on USB-C power. Both were software restarts with unattended autoboot. Serial captures are local in `build/nand-first.log` and `build/nand-second.log`. The link screen launched at 1.45 s of kernel uptime on both runs. This excludes bootloader time and does not measure the first visible frame. Linux 5.10.198-ethergull mounted its embedded rootfs and no persistent filesystems. The LCD process matched the built executable, eth1 negotiated 1000 Mb/s full duplex and live CDP data reached the application.

The user timed startup from power application at approximately **12 s to the first visible screen** and **16 s to Ethernet status**. The roughly 4 s gap includes the time until the application displays status. The user subsequently reported significantly faster startup on USB-C than on PoE. A timed USB-C cold start is still needed for comparison.

#### Original installation details

Only the dynamic UBI volume named `boot` was updated. On this unit it is `/dev/ubi0_4`, 80 usable eraseblocks of 126,976 bytes each. Factory Linux staged the payload in tmpfs over USB ADB. After checking the volume identity, capacity, health and SHA-256 of both the existing volume and staged file, the installer used `ubiupdatevol /dev/ubi0_4 /tmp/egbackup/ethergull.img` and `sync`. The corruption flag and update marker were both zero after writing. The complete readback matched the payload padded with 0xff to the volume size. Boot0, U-Boot, its environment and the factory rootfs were retained.

| Data | Bytes | SHA-256 |
| --- | ---: | --- |
| Factory boot volume | 10,158,080 | `7471c5c8d80b26ac990d672492a02acf55d3f2a859b563b7270885202183f547` |
| Passive boot.img | 8,470,528 | `7cdc9332a67c9a73f6129416f7f5a11f17b8747c3eeaa4f3d66d360af9ce73d6` |
| Passive volume | 10,158,080 | `4e731df6c892a3f8939e2b9236152a5810a64c8bc301b4a33d57d239360c601c` |

### Recovery

Keep the private, Git-ignored `recovery/nand-lume-<serial>/` directory outside build cleanups. It contains the original `ubi0_4.bin`, both environment volumes, MTD data from boot0, uboot and boot_param, the passive build under `installed/` and the Active build under `active-8bf81d3c/`. Run `sha256sum -c SHA256SUMS` inside each directory. These files cover boot recovery only.

The installed kernel deliberately disables MTD and SPI0. For development, interrupt U-Boot and use the RAM staging procedure below. Factory ADB is unavailable in EtherGull. Restoring the factory payload requires a NAND-capable recovery environment. From recovery Linux, verify this board and layout again, confirm that boot is unmounted, stage the verified original `ubi0_4.bin` in RAM and use `ubiupdatevol` on the named boot volume. Verify the full volume hash against the factory row before restarting. Never write the volume backup directly to raw MTD. Restoration has not been tested.

## Technician setup

The installed image defaults to Active. The no-card path passed on the bench. Profile parsing was tested under ARM emulation. Physical card handling still needs bench verification.

1. For normal use, boot without a card. Active chooses one connected port, preferring eth1 when both are up at selection time. Use one cable for an unambiguous result. Moving the cable starts a fresh lease on the next connected port.
2. To change modes, copy [ethergull.ini](../firmware/ethergull.ini) to the root of the first FAT32 partition. Edit it as plain text, insert it before power-up and reboot. No hot reload. The card is mounted read-only and unmounted after parsing.
3. Check the badge on the link screen. A detected card with missing, unreadable or invalid settings selects **SILENT** with **SD ERR**. An undetected card counts as absent. For restricted networks, verify Silent with Ethernet disconnected before connecting. Do not rely on an unverified card for a PoE-only start where link and power arrive together.

| Setting | Effect |
| --- | --- |
| `mode=active` | Request DHCPv4 and run enabled checks on one interface. |
| `mode=silent` | Keep link negotiation and passive observation only. Suppress DHCP, IPv6 configuration, ping and DNS. |
| `mode=development` | Use eth1 only for active tests. Run the serial bootstrap below to enable key-only SSH. No permanent SSH keys in the image. |
| `eth0=yes`, `eth1=yes` | Both default to yes. Set either or both to no to leave them down (OFF). Disabling eth0 preserves PoE power. Development never falls back to eth0 for active checks. Invalid card settings disable both ports. See the [direct-cable suite](../tests/bench/). |
| `checks=yes` | After obtaining a lease, ping the gateway three times and ask the first assigned IPv4 DNS resolver for its reverse record every minute. Set to `no` to disable local and public checks. |
| `internet=yes` | Enable the Internet screen and public tests when checks are enabled. Set `internet=no` to keep local checks only. |
| `ipv6=yes` | Enable SLAAC and DHCPv6 on the selected interface. Set to `no` for IPv4 only. |
| `speed=1000`, `vlan=78`, `gateway=192.0.2.1` | Optional expectations. Set only those needed for this site. These compare results and never configure a switch or assign an address. |

Use one setting per line with no section header. Include mode. The defaults for checks, internet and ipv6 are yes. Use 10, 100 or 1000 Mb/s, VLAN 1–4094 and a dotted IPv4 gateway. Comment whole lines with # or a semicolon. Keep the file within 4096 bytes, 64 lines and 128 characters per line. Duplicates and unknown keys invalidate the profile.

### Reading the results

- Pages rotate every five seconds by default. [Screen settings](../README.md#screen-rotation) allow individual durations and hidden pages. IP and local tests appear on the configured interface. Lease is the duration granted. NO REPLY means the echo requests went unanswered. NO-PTR means DNS answered NXDOMAIN for the gateway reverse lookup. Neither result alone establishes that the network is down.
- The VLAN page separates the LLDP PVID and CDP native VLAN from up to four observed tag IDs over 120 seconds. A profile checks the advertised VLAN. Conflicting advertisements fail that check. WAIT means evidence is missing.
- Link Health shows local and remote gigabit receiver status, idle and CRC errors, carrier drops and uptime. System shows time since the observed link came up, drops since app start and combined RX/TX errors per second sampled over at least five seconds. The MAE0621A driver lacks pair testing.
- IPv6 separates the first prefix in a recent router advertisement, the automatic address and the DHCPv6 address. The listener must see a fresh advertisement after an app restart.
- OT hints use PROFINET, EtherCAT and GOOSE EtherTypes plus common Modbus TCP and EtherNet/IP ports. These are passive indicators only. The source count covers up to 16 distinct MACs per link session. Protocol indicators age out after 120 seconds. No payloads are logged.
- The profile page appears when expectations are set. A missing IP result in Silent mode remains unverified.

### Internet screen

With an IPv4 lease, Active and Development repeat these checks about once a minute. Each ping row reports the average round trip of the replies, with packet loss below it. The targets are Cloudflare (1.1.1.1) and Google (8.8.8.8). No ICMP reply alone does not establish an outage.

- **MS HTTPS** requires a trusted certificate, matching hostname and HTTP 200 from https://www.microsoft.com/robots.txt. The test ignores file formatting. CLOCK means the clock still appears unset after a bounded NTP attempt against time.cloudflare.com and time.google.com.
- **CAPTIVE PORTAL** independently requests `http://www.msftconnecttest.com/connecttest.txt` using [Microsoft’s HTTP probe](https://learn.microsoft.com/en-us/windows-server/networking/ncsi/ncsi-frequently-asked-questions). Only status 200 with the exact body `Microsoft Connect Test` gives NONE. A redirect, HTTP 511 or a different body with status 200 gives POSSIBLE. The test never follows the redirect or submits credentials. An expected response only rules out interception of this particular request.
- DNS, TIMEOUT, CONNECT and other request errors leave the portal question unresolved. The HTTP probe works even when HTTPS is waiting for clock synchronisation. Results expire after 100 seconds or an address change.
- The live USB-powered board returned NONE and PASS. Redirects, substituted content, HTTP 511 and transport failures were exercised with synthetic responses.

Run `tests/internet.sh`, `tests/profiles.sh`, `scripts/test-lcd.sh` and `scripts/test-userspace.sh` after sourcing `scripts/local-deps.sh` and building the image.

## Temporary development access

Power over USB-C, leave the CP2102 connected at 115200 and plug Ethernet into the non-PoE port (eth1). Close other serial terminals. Wait for link. On the prepared host, run from the repository root.

```sh
scripts/build-dev-ssh.sh  # once, after building the cross compiler
python3 scripts/dev-connect.py  # once per development boot
scripts/dev-ssh 'uname -r'
scripts/dev-deploy.sh  # repeat after application edits
```

The Python step requires pyserial and accepts an optional serial device path (default /dev/ttyUSB0). It expects the EtherGull login or a root prompt. It uploads compressed Dropbear tools via serial, reuses the managed eth1 address (or starts DHCP on the original passive image) and binds a key-only root SSH listener to the leased IPv4 address on TCP 2222. This emits network traffic. Use a trusted development network and keep the host's Git-ignored `build/dev/id_ed25519` private. The host key is pinned over serial. The PC needs a route to that address. The helper uses legacy SCP over SSH because the RAM tools omit SFTP.

Run `scripts/dev-ssh` for a shell. Deployment cross-compiles the LCD app, uploads and verifies it, then restarts just the LCD service. It attempts rollback if the process exits during the two-second startup check. Reboot to discard the temporary tools, network configuration and app updates and return to the installed image. On the Active-default build the boot profile decides whether to start DHCP again. Kernel, device tree and initramfs changes require a separate image build.

## Rebuild

This section covers the optional 5.10 factory workflow. For the SDK-free 6.18 build, follow [Build and test](../README.md#build-and-test).

Run from the EtherGull root on the prepared Debian 13 x86-64 host.

```sh
source scripts/local-deps.sh
scripts/build-legacy.sh
scripts/test-userspace.sh
scripts/test-lcd.sh
python3 tests/ram-transfer.py
(cd out && sha256sum -c SHA256SUMS)
```

The HTTPS build uses `scripts/build-internet.sh` to cross-compile curl and mbed TLS from the Buildroot-pinned archives. It bundles the enabled Debian Mozilla roots from the build host’s ca-certificates package. Rebuild to update that trust bundle. The first line selects locally unpacked Debian dependencies under `build/deps`. Omit it on a host with system packages installed. The build uses standard Buildroot host prerequisites plus GCC, make, git, curl, cpio, rsync, bc, flex, bison, m4, libssl-dev, libelf-dev, device-tree-compiler and Debian mkbootimg. QEMU user-mode runs the smoke test. Local directories `build/` and `out/` are ignored by Git.

The build expects these existing source trees under `build/sdk`. It uses Linux Kbuild directly, links the BSP into the kernel source and generates the BSP version header in the object tree. The SDK build and pack wrappers are unused.

| Source | Revision |
| --- | --- |
| kernel/linux-5.10-origin | cfb8235e98a6b4fc33a7c19facc719111630182a |
| bsp | 2fa90ca9d52dc3ab04714801c2ff25d5c311dd70 |
| device/config/chips/t153 | cf27d6c33e6d02ec8a45f16b6cc45688bb467abe |

Source provenance is [Luckfox SDK 260427](https://drive.google.com/drive/folders/1Swm2ayinXq4L5rGLk9S9UeXsooJjFFhx), archive SHA-256 `8b03201cb6312cf055c665a750f3635b4412800d5528b761d5a13a8517356f44`. The board DTS and SoC DTSI offer GPL-2.0+ or MIT. The kernel and BSP contain per-file licensing terms. No exhaustive licence audit was performed.

The build script pins [Buildroot 2026.11](https://buildroot.org/downloads/) and uses Bootlin 2026.08-1 GCC 15.3.0, ARMv7 hard float and musl. Compile applications with `build/br/host/bin/arm-linux-gcc`. For example, put an executable in `firmware/overlay/usr/bin/` and rerun the build. The stock board uses a different dynamic loader.

## Live link screen

![Example of the link screen rendered with simulated gigabit data](link-preview.png)

The preview above uses simulated values. The application reads both interfaces locally. An underline marks the displayed port. Green indicates carrier, amber indicates no carrier and gray indicates that the port is unavailable. The screen follows a newly connected port and falls back to the other connected port when the displayed one loses carrier. With neither connected, it retains the last selection. Error counts are cumulative Linux interface counters. Dashes indicate unavailable data.

The original NAND image starts `eg-lcd link` from S99ethergull. S00ethernet enables both ports after loading the driver, suppresses IPv6 autoconfiguration and leaves IPv4 unconfigured. No DHCP client, forwarding or bridging is needed. Keep USB power connected during RAM tests. Use a non-PoE switch port with USB-C power per [Luckfox’s power guidance](https://wiki.luckfox.com/Luckfox%20Lume/Lume-pinout/POE/).

The renderer sends RGB565 at a requested 1 MHz, compares 8 × 8 tiles and merges adjacent changes. Netlink events wake the screen and a one-second fallback refreshes statistics. The ARM tests exercise link switching, unchanged frames and counter updates. A change from zero to one RX error sends 768 pixel bytes plus LCD commands.

On a fresh boot of this image, see `/run/ethergull.log`. Stop the screen with `/etc/init.d/S99ethergull stop` before running other LCD tools. Restart it with `/etc/init.d/S99ethergull start`. The first bench run used a separately transferred executable on the existing LCD RAM image. Both ports were administratively up and reported no carrier. A subsequent RAM boot with the non-PoE jack connected verified automatic startup and live link selection.

### USB-powered Ethernet bench run

With one cable in the non-PoE jack, both factory Linux and EtherGull reported carrier on `eth1` only. The LCD application selected ETH1 and logged 1000 Mbps. The driver reported full duplex and auto-negotiation enabled. Both error counters read zero. Neither Ethernet port had an IP address and IPv4 forwarding was off. The operator confirmed the link screen and cable change behavior.

| Event | Seconds from kernel start |
| --- | ---: |
| Linux starts /init | 0.68 |
| Init script launches link screen | 0.75 |
| Both Ethernet devices enabled | 3.85 |
| ETH1 reports gigabit link | 6.96 |

One run with USB-C power and no NAND installation. These times exclude U-Boot and do not measure the first visible frame. Local logs are in `build/link-boot.log` and `build/link-check.log`. The zImage SHA-256 was `221bc33a55714684057683bb95d123e1b7ee27d2c7b329f9efe228d4247b6582`.

## Passive switch discovery

![Simulated LLDP page](lldp-preview.png) ![Simulated CDP page](cdp-preview.png)

The examples use synthetic names and addresses. The original NAND build rotates every seven seconds between link status and available neighbor pages. The new build includes the diagnostic pages described above. Changing the active port returns to the link page. Link loss clears that port’s entries. Each port retains the latest valid advertisement per protocol until its TTL expires or the neighbor withdraws it.

- LLDP displays the system name (or chassis ID), port ID, advertised PVID and management IP.
- CDP displays the device ID, port ID, native VLAN and management IP. An ordinary CDP address is labeled ADVERTISED IP when no management address is present.
- Missing fields appear as dashes. PVID and native VLAN are peer claims, independent of any VLAN headers on the received frame. The display uppercases text. The RAM log preserves the advertised case.
- The receiver uses inbound-only libpcap with multicast memberships on each connected interface. It sends no discovery frames or queries and saves no packet captures. The console log at `/run/ethergull.log` can contain local switch details.
- Run `scripts/test-lcd.sh` to exercise synthetic frames, expiry, malformed input and partial redraws under ARM emulation. On the bench, a RAM-only application update received live LLDP and CDP on ETH1 with no IP address. The operator confirmed that the link, LLDP and CDP screens rotated automatically and were readable on the physical LCD. A fresh boot of the repackaged image remains untested.

## LCD development build

The current `out/` payload has a 128 MiB memory node, SPI1 enabled and SPI0 disabled. The DSI panel, touch controller, wireless stack and their unused drivers are disabled. The kernel defaults to console log level 4. The first boot log shows a 2.46 s gap during Ethernet probe. The original 1 s reset assertion was reduced to 100 ms for the Active image. Both PHYs retain 150 ms recovery. The new initramfs loads the Ethernet module in the background from S00ethernet. Check `cat /run/ethernet.log`, `dmesg | grep EtherGull` and `ip -br link` after startup. The console readiness timestamp is kernel uptime, not power-to-first-frame time. See the LCD bench run below for kernel-relative timestamps. See [NAND installation](#nand-installation) for observed startup times.

The two-pass build first compiles the matching Ethernet module, then embeds the module and LCD executable in the final initramfs. The previous working files remain in `build/first-ram-boot/` on the bench host.

### RAM staging

Run `scripts/stage-ram.py` with no arguments to check local hashes and address limits. With the board stopped at the U-Boot prompt and the serial terminal closed, run `scripts/stage-ram.py --port /dev/ttyUSB0` using Python with pyserial. It checks the board and memory map, transfers the DTB and kernel with XMODEM at 115200 baud and verifies CRCs. It prints the volatile boot commands for the serial console and leaves U-Boot stopped. No flash or saveenv command is needed. The revised kernel address is 0x43100000. The staging check allows for XMODEM padding and stops before 0x43c00000. The historical addresses below describe only the first test.

### LCD checks

Use the [header wiring](../README.md#lcd). Disconnect power and the USB-TTL adapter before changing connections. The manual check reads GPIO and SPI metadata only. Stop the live screen first. The GPIO chip is selected by label `3604000.pinctrl`, using offsets 206 (PG14, DC), 207 (PG15, reset) and 112 (PD16, backlight). Unclaimed GPIO lines still need pinmux and electrical verification.

| Command | Purpose |
| --- | --- |
| `eg-lcd check` | Report GPIO ownership and SPI settings without requesting any outputs. |
| `eg-lcd pins` | With the LCD disconnected, measure each control output low then high for five seconds each, in DC, reset, backlight order. |
| `eg-lcd loopback` | With the LCD disconnected and physical pins 19 and 21 bridged, compare 256 bytes at 1 MHz. Remove the jumper before attaching the LCD. |
| `eg-lcd bars slow` | With the LCD attached and no jumper, run the pattern at 1 MHz. Ctrl-C turns off the backlight and releases GPIO. |
| `eg-lcd bars` | Use the same 1 MHz setting. Add `flip` for a 180-degree turn or `bgr` to swap red and blue. Options combine. |
| `eg-lcd raw > /tmp/frame.rgb` | Write the big-endian RGB565 frame without accessing hardware. |

Expect a single white pixel around the perimeter, a black inner border, TL/TR/BL/BR labels and a grayscale strip. Bars run white, yellow, cyan, green, magenta, red, blue and black. Confirm the actual SPI clock, orientation, color order and offsets on the bench. The panel is write-only. A successful transfer alone cannot confirm a visible image.

## LCD bench run, 2026-12-28

The revised kernel and DTB passed XMODEM CRC verification and booted from RAM with the staging addresses above. No previous vdev reservation warning appeared. The DTB reported 128 MiB without a manual correction. No flash or saveenv command was issued.

- zImage SHA-256 `0ec0bc56393e86f25b86e0f7f0e2d733425aa65a70fc9c2134f518b23a8a6e91`
- DTB SHA-256 `9bd37efbbdf2dd1282a036ea9f35248ccd8ca697a6070a7411af46d1092a351f`
- Linux started /init at 0.648 s, down from 5.64 s in the first RAM boot. S99ethergull reported 0.72 s. Both Ethernet interfaces appeared at 3.45 s and stayed down. These are single observations measured from kernel start.
- GPIO offsets 206, 207 and 112 were unclaimed. SPI1 reported mode 0 and eight bits. The `eg-lcd bars slow` command completed the 1 MHz request and enabled the backlight output. No loopback or standalone pin-toggle test was run with the panel attached. The operator confirmed that the displayed test pattern looked correct at 320 × 240 RGB565 with MADCTL `0x70`. No flip or BGR override was needed. The 1 MHz setting is the verified baseline. The physical clock rate was not measured and 8 MHz remains untested.
- Local logs are in `build/lcd-uboot.log`, `build/lcd-boot.log` and `build/lcd-test.log`.

## Original bench status, 2026-12-28

- The first boot payload was 8,726,528 bytes. SHA-256 is `1331e356d15c9bdcc9cc5095cf069bf68d6c3290783ca8d03d3b4766d7f26e14`. Repeated incremental builds produced different hashes. Buildroot picked up the enclosing Git revision in os-release, and Linux records build metadata. Clean-tree reproducibility remains untested.
- The unpacked kernel and DTB match their inputs. The embedded compressed archive matches `out/rootfs.cpio.gz`. The kernel excludes MTD, and the DTB disables SPI0 and UART8 while enabling SPI1 and both GMACs. Vendor device-tree warnings remain in the build log. Check pinmux and live probe results before attaching peripherals.
- The QEMU Cortex-A7 userspace test ran BusyBox, iproute2, ethtool, gpiodetect and a dynamically linked libpcap test. Only loopback is configured automatically. The development serial login is root with an empty password on ttyAS0 at 115200. This image has no ADB daemon. The startup script prints a local device report.
- The factory boot header uses Android v2, 2048-byte pages and kernel address 0x40008000. The development DTB address is 0x42000000, matching the vendor U-Boot configuration. The bootloader may replace or alter the DTB. The factory kernel has kexec disabled.
- The board rebooted unexpectedly during a serial transfer attempt after the host lost ADB permissions. The original kernel, UBIFS root and Ethernet interfaces returned. No flash command was sent. The factory RTC driver reported WATCHDOG-BOOT. The cause remains unknown.

## RAM boot on the Lume, 2026-12-28

One controlled restart from Linux reached U-Boot 2023.04-rc4. Sending spaces during the U-Boot banner interrupted its zero-delay autoboot. The console stayed at 115200 8N1. XMODEM-1K transferred `out/lume.dtb` and `out/zImage`. U-Boot CRC32 matched the host before editing the in-memory tree.

| File | Bytes | CRC32 | Test address |
| --- | ---: | --- | --- |
| lume.dtb | 111254 | f3f82048 | 0x43000000 |
| zImage | 8610992 | 8876f74d | 0x43400000 |

The original DTB describes 512 MiB. Both Boot0 and U-Boot reported 128 MiB. The in-memory DTB was expanded with `fdt addr 43000000 40000`, then corrected with `fdt set /memory@40000000 reg <0x0 0x40000000 0x0 0x08000000>`. The boot arguments were `console=ttyAS0,115200 earlycon=uart8250,mmio32,0x02600000 clk_ignore_unused rdinit=/init mem=128M cma=8M loglevel=7`. No environment was saved and no flash command was used.

**Move the kernel staging address on the next run.** The end of the compressed image overlapped the start of the reserved vdev buffer at 0x43c00000. U-Boot warned about the reservation. Linux subsequently reserved that buffer. For this image, 0x43100000 would clear both the expanded DTB and the buffer. Confirm the live memory map before using that untested address.

- Linux 5.10.198-ethergull started /init at 5.64 seconds of kernel time. Buildroot 2026.11 reached a serial login. The root mount was rootfs with no persistent mounts.
- The board exposed /dev/spidev1.0, two GPIO chips and two dwmac-sunxi Ethernet interfaces. Both ports stayed down. The ethtool driver queries returned Resource busy. No Ethernet traffic or LCD operation was tested.
- Four parallel SHA-256 jobs each processed 128 MiB of zeros and returned the expected digest. The boot ID remained unchanged through the load check. No PoE change was made. The test does not measure power margin.
- Local captures are in `build/ram-boot-serial.log`, `build/ethergull-boot.log` and `build/ethergull-check.log`. At this stage a normal restart still returned to factory Linux.

## Bootloader investigation

No Lume or T153 target was found in [U-Boot](https://github.com/u-boot/u-boot/tree/ece349ade2973e220f524ce59e59711cc919263f) or in the [upstream Linux ARM Allwinner device trees](https://github.com/torvalds/linux/tree/ec4bfec84a86f7dc056c3d44d7bf27e394e2c2d7/arch/arm/boot/dts/allwinner). The vendor U-Boot fork supplies a T153 configuration. Its default package also includes OP-TEE. Whether that component can be omitted is unresolved.

[SyterKit's T153 example](https://github.com/YuzukiHD/SyterKit/blob/1e6944853a4ef37a6111b2a834490f106b78f2ea/boards/tlt153-minievm/board.dts) targets a DDR4 MiniEVM. The Lume uses DDR3. The [SoC build](https://github.com/YuzukiHD/SyterKit/blob/1e6944853a4ef37a6111b2a834490f106b78f2ea/soc/sun8iw22/Makefile) links a binary libdram.a. The [EtherGull loader](../bootloader/README.md) now provides source implementations of Lume DDR3 initialization and SPI NAND boot.
