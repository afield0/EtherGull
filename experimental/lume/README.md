# Linux 6.18 on the Luckfox Lume

The T153 bench board booted [Linux 6.18.71](https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.18.71.tar.xz) from standalone microSD, SPI NAND and over FEL with all four cores, the EtherGull display application, microSD and both Ethernet controllers. The root filesystem runs in RAM. Normal builds keep NAND read-only. The console gives direct root access. Use a trusted bench and a card with a valid `ethergull.ini`. The Active profile runs network tests.

## SSH from a card

The 115200 baud serial root shell remains available. To opt in to SSH, put **one OpenSSH Ed25519 public key** in `ssh.pub` beside a valid `ethergull.ini` at the root of the first FAT32 partition. The key can have a comment. Use Active mode for either jack or Development mode for eth1. Silent mode and invalid profiles leave SSH off. Treat physical access to the card as administrative access.

```sh
# On the build host, substitute your mounted card path
cp ~/.ssh/id_ed25519.pub /path/to/card/ssh.pub
```

Reboot. Compare the SSH host fingerprint with the one printed on the serial console before accepting it. The host key is generated in RAM for each boot. Use a fresh known-hosts file for a new boot. Retain it for the whole session.

```sh
hosts=$(mktemp)
ssh -o UserKnownHostsFile="$hosts" -i ~/.ssh/id_ed25519 gull@BOARD_IP
# On the Lume
sudo -n id
```

Dropbear binds to the selected interface on port 22. Password authentication and SSH forwarding are compiled out. Root SSH logins are disabled. The fixed `gull` account (UID 1000) has unrestricted passwordless sudo. Removing the public key and rebooting disables the service. The card is read once at startup. The image builder also accepts `scripts/build-standalone-sd.sh --splash --ssh-pub ~/.ssh/id_ed25519.pub`. Keep private keys off the card. Do not distribute an image containing your login key.

## Temperature monitoring

The 6.18 image starts the [T153 sensor driver](temperature.h) at boot. The System screen adds CPU and DDR temperatures when readings are available. Run `eg-temp` over SSH or serial for current and peak readings in °C. Any user can read the underlying Linux hwmon files.

```sh
eg-temp
cat /run/lume-hwmon/temp1_input /run/lume-hwmon/temp2_input
```

Both channels are on the SoC. The DDR channel does not directly measure individual DRAM cells. Each reading averages ten samples taken about 100 ms apart. Peaks track the highest such averages since boot and reset on reboot. The display refreshes its temperature data every five seconds. Missing calibration or a busy clock disables this feature without blocking Ethernet or the display. This is monitoring only, with no automatic throttling.

The calibration words at SID offsets 0x2c and 0x30 and two-slope conversion follow the sun8iw22 thermal definitions in the Luckfox BSP. GPADC3 and TSENSOR use the oscillator and bus clock gates in the T153 CCU. On a 480 MHz DDR test boot, four parallel hash workers raised the recorded CPU and DDR peaks to 49.3 and 49.6 °C. Both readings fell back to about 41 °C after the workers finished. A subsequent PoE cold boot restored both sensors automatically and reported 39.1 °C CPU and 38.7 °C DDR.

## Memory integrity

The default is **480 MHz DDR3** and 1,008 MHz CPU. [Extended copy tests](../../bootloader/README.md#clock-and-storage-trials) found intermittent errors at 933 MHz even with re-centered lanes. Experimental 933 MHz SD loaders read the factory calibration page from SPI NAND and validate it against the chip ID and known Lume memory profile. With a valid record the loader retains its per-bit settings and remeasures the common lane delays. If the page is missing or unusable, the [independent SRAM calibrator](../../bootloader/README.md#automatic-calibration-on-the-618-sd-images) measures settings during boot. Failed 933 MHz validation triggers a 480 MHz recovery attempt. The USB `lab-fast` baseline retains 480 MHz DDR3.

The independent calibrator passed 900 mixed-data copy and CRC checks across two FEL starts with the factory reader disabled. The physical NAND record remained intact. Earlier 933 MHz trials passed fixed patterns and zero-stream SHA checks, but concurrent copies of two real EG01 bundles showed errors in 12 of 50 checks. Several differed by bit 5 of an odd byte. Three sets of 50 checks across two RAM starts passed at 480 MHz. This is a bench observation. Using this board’s saved calibration at 933 MHz, [two RAM-only trials](../../bootloader/README.md#ram-only-calibration-trial) passed 900 checks with two or four workers. These tests cover one board and two software resets. A later cold boot with unchanged factory values produced one intermittent CRC mismatch. See the [automatic calibration results](../../bootloader/README.md#automatic-calibration-on-the-618-sd-images) for the revised timing checks. The earlier 5.10 NAND loader selected its original uncalibrated 933 MHz profile. Avoid flash updates under that profile.

For a mixed-data stress test copy two different known-good route-2 bundles into RAM, verify their SHA-256 digests against the build host and run [check-copies.sh](check-copies.sh) with both paths as root. For an additional byte comparison, build [compare-copies.c](compare-copies.c) with `arm-linux-gcc -static -Os -s experimental/lume/compare-copies.c -o build/compare-copies` after sourcing `build/env`. Run it once per worker with one 6,000,000–7,340,032 byte file path. Each process checks 200 copies using about 14 MiB. Check memory availability before launching concurrent workers. Compare the source hashes against the host again afterward. The separate [ram-check.c](ram-check.c) test uses arithmetic patterns and can miss errors seen with real images.

With the 25 MHz SD reader and LZ4 kernel, three cold starts reached the splash at an estimated 1.29 s, Linux entry at 1.297 s, the link frame at 3.081–3.092 s and carrier at 6.080–6.161 s. The same 1,008/480 MHz profile passed 450 copy and CRC checks, 800 byte comparisons and 96 SHA-256 digests of 32 MiB each in a FEL trial. CPU and DDR peaks were 62.8 and 63.2 °C.

Two earlier native 480 MHz DDR splash card starts reached estimated logo backlight in 1.277 s, Linux entry in 1.672–1.673 s, the complete link frame in 3.677–3.679 s and carrier in 6.625–6.626 s. Timing starts at the first DDR message. Earlier tables below describe the older builds.

## Reset and recovery

The hardware watchdog is fed every four seconds and resets the board after 16 seconds without a feed. Stopping the feeder triggered a real reset on the bench. This detects a system hang that stops scheduling the feeder. It does not detect an isolated application hang. Use `sudo /sbin/reboot` for a restart or `sudo /sbin/eg-fel` for one-shot USB recovery with the EtherGull loader. Both were tested. Without a card the expected profile is Active and SSH remains disabled. Card-free selection passed a simulated profile test. A physical card-free 6.18 boot still needs verification.

## Board support

The [lab driver](io.h) sets up a fixed set of T153 pins, gates and resets. The build includes it alongside the existing CPU callbacks, with no vendor kernel modules. It is specific to this Lume wiring and the tested clock profiles.

* **Display.** GPIO character devices expose PG14, PG15 and PD16 for data/command, reset and backlight. SPI1 runs at 1 MHz through the upstream sun6i driver. Init binds the display to spidev with a driver override. The controller reports unavailable DMA channels and uses programmed I/O. The app requests 240 × 320 RGB565 portrait mode. The UART backlight marker follows completion of the first frame transfer.
* **Card.** The upstream sunxi MMC driver uses four data lines, fixed 3.3 V and a maximum 12 MHz card clock. Keep the card inserted throughout the session. Profile selection mounts FAT32 read-only. The loader and development payload on the bench card both matched their host SHA-256 checksums.
* **Ethernet.** The two DWMAC controllers share the first MDIO bus. Both PHYs reported ID `0x7b744412`. The PHY fixup enables the external 125 MHz transmit reference. Before this change the PoE port received discovery packets but DHCP timed out. With it, the port negotiated gigabit full duplex, obtained a DHCPv4 lease and configured IPv6. The same four public chip ID words feed the existing stable MAC algorithm on 5.10 and 6.18.

## Build and run

Install the host `lz4` command. Linux compresses the kernel and embedded uncompressed initramfs together with LZ4. Early userspace starts the display before BusyBox symlink installation and network setup.

Use the [Debian host prerequisites](../../README.md#build-and-test) and run from a fresh checkout. No Luckfox SDK, 5.10 build, board dump, private key or connected hardware is required.

```sh
scripts/build-lume.sh
scripts/test-lume.sh
```

The default build runs `scripts/build-userspace.sh` for Buildroot, Bootlin, BusyBox, networking tools, HTTPS and certificates. The 6.18 kernel builder adds Dropbear and sudo and creates a dedicated initramfs under `build/upstream/`. The build then packages the splash card and compiles an EG01-only NAND loader. All outputs stay under `build/`. To iterate on the kernel or LCD after the first build, run `scripts/build-lab-kernel.sh` and `scripts/build-standalone-sd.sh --splash`. Run the full build to refresh all checksums before testing.

Start in a fresh [FEL session](../../bootloader/README.md#persistent-fel-development-card) with the serial console free. The host needs pyserial and sunxi-fel.

```sh
python3 -B bootloader/bench.py lab --console /dev/ttyUSB0
```

To include a dedicated PoE cycle, add the verified physical USB path and switch hook described in the bench instructions. The `lab` action checks the manifest and staging bounds, initializes DDR and verifies the 480 MHz CPU profile. It reads back the DTB, zImage and launcher over USB before entering Linux. Each run records serial evidence in `build/bootloader/lab-*/uart.log`. The board remains at a 115200 baud shell after the host exits. Use the `kernel` action from fresh FEL to run the 5.10 baseline again.

The host checks the kernel version, SMP, timer, SD profile, display process, first frame and both PHY IDs. It can pass with no Ethernet cable. To inspect live network results from the serial shell, use

```sh
cat /run/eg-profile /run/ethernet.log
ip -br address
tail /run/ethergull.log
cat /run/eg-eth0.check /run/eg-eth0.internet
```

## Initial console-only baseline

The small device tree describes 128 MiB RAM, a Cortex-A7 GIC, four CPUs, the physical ARM timer and UART0. The FEL helper sets up UART pin mux and clocks. The build includes the project's [T153 SMP callbacks](../../bootloader/lume_smp.h) in the ARM sunxi object via a compiler include. The build verifies the SPI driver before and after the FIFO reset and NAND transfer patches. The physical timer avoids relying on synchronized virtual offsets from resident firmware. The baseline device tree assumes the FEL clock profile.

| Check | Revised image on PoE |
| --- | --- |
| Linux release | 6.18.71-ethergull-lab |
| CPU startup | 4 online at 0.1085 s of kernel time |
| Timer | 24 MHz physical, arch_sys_counter |
| Serial readiness | 1.100 s from FEL execute |
| Memory at init | 123736 KiB total, 110744 KiB available |
| SHA-256, one 32 MiB stream | 3.73 s |
| SHA-256, four concurrent 32 MiB streams | 4.07 s total |

The first image reached the ready marker in 1.098 s. The revision added CPU clock information and a controlling terminal. Times exclude power negotiation, DDR initialization and USB transfer. The minimal shell runs fewer services than [production 5.10](../../bootloader/README.md#poe-and-fel-baseline-before-the-kernel-port), so these timings cannot predict full application startup.

For the load test, run the following at the lab shell. All four digests matched the host digest of 32 MiB of zeros. Per-core user time increased on all four CPUs. The interrupt error count remained zero.

```sh
head -5 /proc/stat
cat /proc/uptime
for n in 1 2 3 4; do
    (dd if=/dev/zero bs=65536 count=512 2>/dev/null | sha256sum) &
done
wait
cat /proc/uptime
head -5 /proc/stat
tail -1 /proc/interrupts
```

## Integrated application on the bench

Two consecutive PoE cold starts with the PHY reference enabled reached IPv4 leases at board uptime 5.81 and 5.84 seconds. On the second, the host saw the serial shell marker at 1.972 seconds and the backlight marker at 3.535 seconds from FEL execute. The application reported 2.701 seconds of board uptime at the backlight marker. USB transfer and readback precede FEL execute, so this does not measure wall time from applying power.

Both runs received an IPv4 lease, configured IPv6 and showed zero loss to Cloudflare and Google. The Microsoft connectivity response matched, and HTTPS passed after clock synchronization. The gateway did not answer ICMP. CDP and LLDP reported the expected switch port and VLAN. Only the PoE Ethernet jack had a cable. Detection of both PHYs does not confirm traffic on the second jack.

## Full-speed development boot

The optional [E907 splash trial](../splash/README.md) draws the portrait boot logo in parallel with SD loading. It supports standalone SD and FEL and reads a separate EGSPLASH.BIN payload.

With a persistent FEL card, run `python3 -B bootloader/bench.py lab-fast` in place of `lab`. This path checks DDR3 training at 480 MHz and steps the CPU through 480, 720 and 1,008 MHz. It verifies the clock settings before launching a separate DTB. The fast configuration drops earlycon and sets loglevel 4. Init still prints timer and SMP evidence from the kernel log. The verbose 480 MHz path remains available.

At full CPU speed the display initially timed out on one-byte commands. The [SPI patch](spi-reset.patch) waits up to 100 µs for both FIFO resets to clear before the driver fills the FIFO. The display stays at 1 MHz. The patched FEL boot reached the shell marker at 0.717 s and the first-frame backlight marker at 2.263 s from execute, compared with 1.972 s and 3.535 s on the verbose baseline. These runs changed both clocks and logging.

### Standalone microSD

After the kernel build, use the standard SD image tools (sfdisk, dosfstools and mtools). ARM emulation tests need Python Unicorn.

```sh
scripts/build-standalone-sd.sh --lab
sha256sum -c build/ethergull-lab-sd.img.sha256
make -C bootloader test-lab-card
```

The script creates `build/ethergull-lab-sd.img` (256 MiB). Writing a whole image replaces the destination partition table and files. Use a spare card. The ROM loads the GPL loader at sector 16. The loader uses only the SD card for the kernel. It checks and starts `EGLAB.BIN` on the first FAT32 partition. Its default profile is Active. It ignores the 5.10 file `EGDEV.BIN`, which can coexist on an upgraded development card. Future lab updates can replace just `EGLAB.BIN` from `build/upstream/images/fast/` after verifying the file. Keep the card in place during operation.

Standalone boot replaces persistent FEL on that card. To return to production, power down and remove the card. For automatic USB development, swap to a [persistent FEL card](../../bootloader/README.md#persistent-fel-development-card) or restore its verified 64 KiB stub at sector 16. On the upgraded bench card only, `EGFEL.LDR` and `EGLAB.LDR` hold copies of the two loaders. The original pre-partition backup is also retained off-board.

Capture a fresh power-on over UART with `python3 -B bootloader/lab_cycle.py --log build/upstream/cold.log`. Optionally add `--cycle-hook /absolute/path/to/hook` for a dedicated PoE port. The tool checks the SD route, kernel, timer, SMP, card profile, PHYs and first frame. Carrier is optional. Use a new log file for each boot.

| PoE cold start | Kernel handoff | Shell ready | Backlight | Carrier |
| --- | ---: | ---: | ---: | ---: |
| 1 | 1.521 s | 2.211 s | 3.756 s | 6.407 s |
| 2 | 1.522 s | 2.211 s | 3.757 s | 6.417 s |
| 3 | 1.521 s | 2.220 s | 3.765 s | 6.405 s |

Host UART timings start at the first DDR banner and exclude switch negotiation and ROM startup. All three reads completed without the one-bit retry. Backlight is a software marker after the frame transfer. The 480 MHz display was visually confirmed. Only the PoE jack was cabled for these tests.

### NAND compatibility and recovery

The default build creates `build/upstream/images/fast/nand-candidate.bin` and `build/upstream-nand/ddr-selector.bin`. They are a logical boot volume and a separate loader for the bench layout. Neither is a complete flash image. The 8,254,885-byte bench bundle fit within the 10,158,080-byte limit (80 × 126,976). Run `make -C bootloader test-upstream-nand` after building to exercise the linked loader with simulated media and both real 6.18 bundles. It accepts a route-1 SD override, falls back to route-2 NAND, and rejects corrupt, wrong-route and Android payloads. The selector looks for `EGDEV.BIN` on a data-only card. For this override, copy `build/upstream/images/fast/EGLAB.BIN` as `EGDEV.BIN`.

The EG01-only loader is separate from the previous loader. The latter includes legacy Android image recognition, built using archived compatibility data. Only the historical `test-lab-nand PINS=...` test requires a previous production archive and 5.10 artifacts.

#### SDK-free NAND validation

On the bench Lume we installed the clean build from `ac3c0c3` with 1,008 MHz CPU and 480 MHz DDR3. The EG01-only loader first booted the earlier kernel through FEL, then from its installed NAND slots. We verified each slot and preserved all six factory copies. A temporary FEL maintenance boot loaded both kernel bundles in RAM. The old volume matched its backup before the update. The full updated volume and Boot0 partition matched their predicted SHA-256 hashes, including padding.

| Artifact | SHA-256 |
| --- | --- |
| GPL loader | `c2102344dfea664b395211dbaa55b323d7bf0466e6fe98a03cd3205a934b3cbf` |
| NAND EG01 bundle | `4589e804092f39ed8c88a919bc46eeb9fd6dc43205feb373e508663833c3e9e5` |

Three card-free PoE starts confirmed kernel build #2, all four cores, splash takeover and the default Active profile. No DDR retry occurred. Times in seconds start at the first DDR message and exclude power delivery and BootROM. Splash is estimated from E907 cycles. The link frame uses the application's serial transfer marker.

| Start | NAND read duration | Splash estimate | Linux handoff | Link frame | Carrier |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 0.5635 | 0.8554 | 1.0074 | 2.7918 | 4.8303 |
| 2 | 0.5639 | 0.8534 | 1.0049 | 2.8088 | 4.8279 |
| 3 | 0.5640 | 0.8534 | 1.0061 | 2.8100 | 4.8395 |

The carrier column records the first physical link on either jack. On the third boot, both jacks negotiated gigabit. The non-PoE jack came up first and received no DHCP offer during the observation window. Briefly taking it down moved DHCP to the PoE jack, where DHCP, LLDP, CDP and Internet tests passed. After we restored the non-PoE interface, the LCD log followed eth1 while IP tests stayed on eth0. Use one cable for unambiguous results.

The installed kernel passed 96 SHA-256 digests across four workers while the LCD continued updating. Both temperature channels peaked at 52.2 °C. After the cold starts we attached UBI read-only and verified both padded hashes again. The ECC failure count and UBI corruption and update flags were zero.

#### Earlier 5.10 to 6.18 migration

The bench upgrade used the 480 MHz DDR3 `splash-nand` build. It first booted the existing 5.10 NAND kernel from a FEL rehearsal. We updated slot 1 then slot 0 and verified all eight blocks after each operation. The six factory loader copies remained unchanged. A separate 6.18 FEL maintenance boot updated the UBI boot volume. Both padded SHA-256 digests matched the host predictions and the ECC failure, corruption and incomplete-update counters were zero.

With the bootable card still present and its legacy override set aside, `fel_reset.py --nand-lab` launched the same loader in SRAM. It read 6.18.71 from NAND in 0.564 s. The estimated splash was 0.941 s, the link frame 2.915 s and carrier 5.984 s from the first DDR banner. Use `lab_cycle.py --nand-lab --splash frame --log PATH` with the card removed to time a BootROM start. The legacy `--nand` mode checks 5.10.

Three standalone PoE starts with the card removed selected NAND, completed the E907 frame and entered Active mode with four cores and no DDR retry. Times in seconds start at the first DDR message and exclude power negotiation and BootROM. The splash estimate uses E907 cycles. The link frame is the application’s serial marker after transfer.

| Start | NAND read duration | Splash estimate | Linux handoff | Link frame | Carrier |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 0.5646 | 0.8533 | 1.0065 | 2.8004 | 5.8703 |
| 2 | 0.5645 | 0.8526 | 1.0060 | 2.8007 | 5.8698 |
| 3 | 0.5646 | 0.8535 | 1.0067 | 2.7911 | 5.7995 |

### NAND inspection and maintenance

`sudo /sbin/eg-ubi` loads the SPI NAND module on demand, checks the five-partition bench layout and attaches the system partition. Check `cat /sys/class/ubi/ubi0/ro_mode` for 1. There is no automatic UBI scan at boot. Boot0 and the entire 10,158,080-byte boot volume matched archived SHA-256 digests. Larger PIO reads were inconsistent, so [the driver patch](spi-nand.patch) caps NAND operations at one 64-byte FIFO. Two full reads matched after the change.

```sh
sudo /sbin/eg-ubi
sudo sha256sum /dev/mtd0ro /dev/ubi0_4
sudo /sbin/eg-boot-volume check /tmp/installed.eg01 /tmp/next.eg01
```

Use the exact archived route-2 bundles for the installed and candidate versions. Check their SHA-256 digests separately. The checker validates sizes, ARM and DTB headers, CRC, volume health and the entire previous volume including erased padding. A CRC is not a signature.

All normal device trees mark every partition read-only. Only the explicit FEL `install.py boot-lab --fast --maintenance` path changes the RAM copy of the device tree to allow writes to `sys`. Use the 480 MHz DDR initialization (`init`) and the same CPU steps as `bench.py lab-fast`. Attaching a writable UBI device can itself change metadata. The separate `install` operation uses UBI volume update and full readback. It was tested on the bench Lume with the exact archived 5.10 and 6.18 bundles. The update is single-slot and interrupting it can require FEL recovery. Retain the known-good 5.10 maintenance image, full backups and USB recovery access.

### Repeat the stability check

Copy [soak.sh](soak.sh) to the lab RAM filesystem and run `sh /tmp/soak.sh` at the serial shell. It starts four workers, checks 90 digests per worker against the expected SHA-256 of 32 MiB of zeros, and checks for SPI activity and kernel faults. An optional argument sets the number of rounds per worker. Allow several screen refresh intervals when using a smaller count. The hash test stresses the CPUs. Separate DDR testing covered four passes over 128 MiB at 933 MHz.

On the third standalone boot the four workers finished in 175.14 seconds. All 360 digests matched (11.25 GiB total). The display kept refreshing, SD readback matched and the PoE interface reported zero RX/TX errors. Public pings and HTTPS continued to pass. A separate four-round run of the script verified 16 more digests. This is a short bench test. That run predates the hwmon driver.

### Temporary network profile

For a [direct-cable test](../../tests/bench/), remove the card and use a fresh FEL session with the usual `init` and `lab-fast` CPU clock steps. Add `--profile tests/bench/ethergull.ini` to `boot-lab --fast` with a fresh serial log. The host validates the profile and stages it as `/etc/ethergull.ini` in a temporary initramfs. Check for `RAM` in `/run/eg-profile`. A detected card takes precedence. Restarting discards the temporary profile and leaves NAND unchanged.

### Port selection build

The bench Lume now runs 6.18.71 build 4, ID `73671049`. The NAND boot volume including padding matched SHA-256 `67d76f750f97e7f20982c9eca693cdd445b5896cd140fc3f007f187873fc6c8d`. Boot0 was unchanged. Port settings now apply before link negotiation. The first cold start reached the link screen in 2.81 seconds and carrier in 5.87 seconds. The additional second before carrier allows card detection before enabling either port.

With USB-TTL and both Ethernet cables attached, 50 consecutive PoE cold starts on this NAND build all passed. The host checked the firmware ID, NAND route, default Active profile, four cores, timer, splash and display markers on each boot. No DDR or SD retries occurred. Times below start at the first DDR message, except the NAND read duration. The screen marker indicates completion of the first frame transfer.

| Measurement in seconds | Minimum | Median | Maximum |
| --- | ---: | ---: | ---: |
| Estimated splash | 0.8509 | 0.8534 | 0.8561 |
| Linux handoff | 1.0036 | 1.0058 | 1.0082 |
| Link screen | 2.7883 | 2.8000 | 2.8102 |
| Ethernet carrier | 5.7884 | 5.8693 | 6.8391 |

Median NAND read duration was 0.5644 seconds. The [test runner](../../tests/bench/README.md#capture-and-repeated-boots) stores one UART trace per start. This run predates the versioned card candidate.
