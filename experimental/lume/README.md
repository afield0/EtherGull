# Linux 6.18 on the Luckfox Lume

The T153 bench board booted [Linux 6.18.71](https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.18.71.tar.xz) twice over FEL. This is a RAM-only serial bring-up image. It leaves the installed NAND system and development card intact. There is no LCD application, network, MMC or NAND driver configured for the board yet. The serial shell gives direct root access on a trusted bench.

## Build and run

Start from a [working EtherGull build](../../docs/development-image.md#rebuild). The build reads the existing Bootlin ARM cross compiler, BusyBox and musl library. It requires dtc, curl, xz and standard Linux kernel build dependencies. It downloads and verifies the pinned kernel tarball on first use. Kernel sources, objects, initramfs list and image pair live under `build/upstream/`. The production kernel, BSP modules, device trees, initramfs and `out/` are separate.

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

## What booted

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

Next, bring up pin control, clocks and resets for GPIO and SPI1, then validate the LCD. Ethernet requires separate MAC, PHY and clock work. Keep the lab image on FEL until its device support and boot source handling are ready.
