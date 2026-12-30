# Linux 6.18 on the Luckfox Lume

The T153 bench board booted [Linux 6.18.71](https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.18.71.tar.xz) from standalone microSD and over FEL with all four cores, the EtherGull display application, microSD and both Ethernet controllers. This experimental image runs in RAM and leaves NAND untouched. The console gives direct root access. Use a trusted bench and a card with a valid `ethergull.ini`. The Active profile runs network tests.

## Board support

The [lab driver](io.h) sets up a fixed set of T153 pins, gates and resets. The build includes it alongside the existing CPU callbacks, with no vendor kernel modules. It is specific to this Lume wiring and the tested clock profiles.

* **Display.** GPIO character devices expose PG14, PG15 and PD16 for data/command, reset and backlight. SPI1 runs at 1 MHz through the upstream sun6i driver. Init binds the display to spidev with a driver override. The controller reports unavailable DMA channels and uses programmed I/O. The app requests 240 × 320 RGB565 portrait mode. The UART backlight marker follows completion of the first frame transfer.
* **Card.** The upstream sunxi MMC driver uses four data lines, fixed 3.3 V and a maximum 12 MHz card clock. Keep the card inserted throughout the session. Profile selection mounts FAT32 read-only. The loader and development payload on the bench card both matched their host SHA-256 checksums.
* **Ethernet.** The two DWMAC controllers share the first MDIO bus. Both PHYs reported ID `0x7b744412`. The PHY fixup enables the external 125 MHz transmit reference. Before this change the PoE port received discovery packets but DHCP timed out. With it, the port negotiated gigabit full duplex, obtained a DHCPv4 lease and configured IPv6. The same four public chip ID words feed the existing stable MAC algorithm on 5.10 and 6.18.

## Build and run

Start from a [working EtherGull build](../../docs/development-image.md#rebuild). The build reads the existing Bootlin ARM cross compiler, BusyBox, musl, libgpiod, libpcap, iproute2, ethtool, DHCP scripts, eg-curl and CA bundle. It requires dtc, fdtput, fdtget, patch, curl, xz and standard Linux kernel build dependencies. It downloads and verifies the pinned kernel tarball on first use. Kernel sources, objects, initramfs list and image pair live under `build/upstream/`. The production kernel, BSP modules, device trees, initramfs and `out/` are separate.

```sh
make -C bootloader verify lab-clocks cpu-clock
scripts/build-lab-kernel.sh
python3 -B bootloader/test_lab_boot.py
```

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

The small device tree describes 128 MiB RAM, a Cortex-A7 GIC, four CPUs, the physical ARM timer and UART0. The FEL helper sets up UART pin mux and clocks. The build includes the project's [T153 SMP callbacks](../../bootloader/lume_smp.h) in the ARM sunxi object via a compiler include. The build checks the SPI driver source digest before and after applying the FIFO reset patch. The physical timer avoids relying on synchronized virtual offsets from resident firmware. The baseline device tree assumes the FEL clock profile.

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

With a persistent FEL card, run `python3 -B bootloader/bench.py lab-fast` in place of `lab`. This path checks DDR3 training at 933 MHz and steps the CPU through 480, 720 and 1,008 MHz. It verifies the clock settings before launching a separate DTB. The fast configuration drops earlycon and sets loglevel 4. Init still prints timer and SMP evidence from the kernel log. The verbose 480 MHz path remains available.

At full CPU speed the display initially timed out on one-byte commands. The [SPI patch](spi-reset.patch) waits up to 100 µs for both FIFO resets to clear before the driver fills the FIFO. The display stays at 1 MHz. The patched FEL boot reached the shell marker at 0.717 s and the first-frame backlight marker at 2.263 s from execute, compared with 1.972 s and 3.535 s on the verbose baseline. These runs changed both clocks and logging.

### Standalone microSD

After the kernel build, use the standard SD image tools (sfdisk, dosfstools and mtools). ARM emulation tests need Python Unicorn.

```sh
scripts/build-standalone-sd.sh --lab
sha256sum -c build/ethergull-lab-sd.img.sha256
make -C bootloader test-lab-card
```

The script creates `build/ethergull-lab-sd.img` (256 MiB). Writing a whole image replaces the destination partition table and files. Use a spare card. The ROM loads the GPL loader at sector 16. This SD-only loader checks and starts `EGLAB.BIN` on the first FAT32 partition. Its default profile is Active. It ignores the 5.10 file `EGDEV.BIN`, which can coexist on an upgraded development card. Future lab updates can replace just `EGLAB.BIN` from `build/upstream/images/fast/` after verifying the file. Keep the card in place during operation.

Standalone boot replaces persistent FEL on that card. To return to production, power down and remove the card. For automatic USB development, swap to a [persistent FEL card](../../bootloader/README.md#persistent-fel-development-card) or restore its verified 64 KiB stub at sector 16. On the upgraded bench card only, `EGFEL.LDR` and `EGLAB.LDR` hold copies of the two loaders. The original pre-partition backup is also retained off-board.

Capture a fresh power-on over UART with `python3 -B bootloader/lab_cycle.py --log build/upstream/cold.log`. Optionally add `--cycle-hook /absolute/path/to/hook` for a dedicated PoE port. The tool checks the SD route, kernel, timer, SMP, card profile, PHYs and first frame. Carrier is optional. Use a new log file for each boot.

| PoE cold start | Kernel handoff | Shell ready | Backlight | Carrier |
| --- | ---: | ---: | ---: | ---: |
| 1 | 1.521 s | 2.211 s | 3.756 s | 6.407 s |
| 2 | 1.522 s | 2.211 s | 3.757 s | 6.417 s |
| 3 | 1.521 s | 2.220 s | 3.765 s | 6.405 s |

Host UART timings start at the first DDR banner and exclude switch negotiation and ROM startup. All three reads completed without the one-bit retry. Backlight is a software marker after the frame transfer. The 480 MHz display was visually confirmed. Only the PoE jack was cabled for these tests.

### NAND compatibility and recovery

The build also creates `build/upstream/images/fast/nand-candidate.bin` for offline tests. This run produced 5,963,196 bytes within the 10,158,080-byte limit of the bench boot volume (80 × 126,976). Use `make -C bootloader test-lab-nand PINS=/path/to/production-backup` with the existing production artifacts and saved loader binaries. The test compares the linked selector against the backup, then runs that ARM code with simulated media. It accepted the route-2 lab bundle, rejected a corrupt payload and a route-1 bundle, and honored the existing 5.10 SD override.

**Keep 5.10 installed in NAND.** There has been no physical 6.18 NAND installation. The lab still provides an unrestricted serial root shell and assumes an inserted SD card for its profile check. Before migration, validate card-free startup, restrict console access and rehearse recovery with a known-good 5.10 maintenance image and verified boot-volume backup. Preserve the installed loader and use UBI-aware maintenance tooling for volume 4. The lab image has no NAND updater.

### Repeat the stability check

Copy [soak.sh](soak.sh) to the lab RAM filesystem and run `sh /tmp/soak.sh` at the serial shell. It starts four workers, checks 90 digests per worker against the expected SHA-256 of 32 MiB of zeros, and checks for SPI activity and kernel faults. An optional argument sets the number of rounds per worker. Allow several screen refresh intervals when using a smaller count. The hash test stresses the CPUs. Separate DDR testing covered four passes over 128 MiB at 933 MHz.

On the third standalone boot the four workers finished in 175.14 seconds. All 360 digests matched (11.25 GiB total). The display kept refreshing, SD readback matched and the PoE interface reported zero RX/TX errors. Public pings and HTTPS continued to pass. A separate four-round run of the script verified 16 more digests. This is a short bench test. The lab configuration has no thermal monitoring.
