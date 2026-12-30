# Linux 6.18 on the Luckfox Lume

The T153 bench board booted [Linux 6.18.71](https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.18.71.tar.xz) over FEL with all four cores, the EtherGull display application, microSD and both Ethernet controllers. This experimental image runs in RAM and leaves NAND untouched. The console gives direct root access. Use a trusted bench and the persistent FEL development card with a valid `ethergull.ini`. The Active profile runs network tests.

## Board support

The [lab driver](io.h) sets up a fixed set of T153 pins, gates and resets. The build includes it alongside the existing CPU callbacks, with no vendor kernel modules. It is specific to this Lume wiring and the FEL clock profile.

* **Display.** GPIO character devices expose PG14, PG15 and PD16 for data/command, reset and backlight. SPI1 runs at 1 MHz through the upstream sun6i driver. Init binds the display to spidev with a driver override. The controller reports unavailable DMA channels and uses programmed I/O. The app requests 240 × 320 RGB565 portrait mode. The UART backlight marker follows completion of the first frame transfer.
* **Card.** The upstream sunxi MMC driver uses four data lines, fixed 3.3 V and a maximum 12 MHz card clock. Keep the card inserted throughout the session. Profile selection mounts FAT32 read-only. The loader and development payload on the bench card both matched their host SHA-256 checksums.
* **Ethernet.** The two DWMAC controllers share the first MDIO bus. Both PHYs reported ID `0x7b744412`. The PHY fixup enables the external 125 MHz transmit reference. Before this change the PoE port received discovery packets but DHCP timed out. With it, the port negotiated gigabit full duplex, obtained a DHCPv4 lease and configured IPv6. The same four public chip ID words feed the existing stable MAC algorithm on 5.10 and 6.18.

## Build and run

Start from a [working EtherGull build](../../docs/development-image.md#rebuild). The build reads the existing Bootlin ARM cross compiler, BusyBox, musl, libgpiod, libpcap, iproute2, ethtool, DHCP scripts, eg-curl and CA bundle. It requires dtc, curl, xz and standard Linux kernel build dependencies. It downloads and verifies the pinned kernel tarball on first use. Kernel sources, objects, initramfs list and image pair live under `build/upstream/`. The production kernel, BSP modules, device trees, initramfs and `out/` are separate.

```sh
make -C bootloader verify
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

The small device tree describes 128 MiB RAM, a Cortex-A7 GIC, four CPUs, the physical ARM timer and UART0. The FEL helper sets up UART pin mux and clocks. The build includes the project's [T153 SMP callbacks](../../bootloader/lume_smp.h) in the ARM sunxi object without patching the downloaded sources. The physical timer avoids relying on synchronized virtual offsets from resident firmware. This device tree assumes the FEL clock profile.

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

Use the persistent development card during this stage. The image has no NAND installation path and assumes the FEL CPU and UART clock setup. Keep the 5.10 kernel for autonomous boots. The first frame and backlight signal are software checks. Visually confirm the display and exercise the other Ethernet jack before promoting this build.
