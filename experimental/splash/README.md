# E907 portrait splash experiment

The T153 starts a small RV32 program after DDR3 training while the Cortex-A7 loads the kernel. There are two matched builds, standalone [Linux 6.18 SD](../lume/README.md) and the NAND appliance. The [6.18 NAND upgrade](../lume/README.md#nand-compatibility-and-recovery) retains the same display wiring and 6 MHz splash as 5.10. The standard non-splash SD build and persistent FEL card remain available.

## Standalone SD

Use the ARM lab build dependencies, a native C compiler and a RISC-V bare-metal toolchain supporting RV32IMC and Zicsr. Debian packages are `gcc-riscv64-unknown-elf` and `binutils-riscv64-unknown-elf`. The tests need Python Unicorn.

```sh
scripts/build-lume.sh
make -C bootloader test-splash-sd
sha256sum -c build/ethergull-splash-sd.img.sha256
```

The 256 MiB image includes the splash loader, `EGSPLASH.BIN` and an Active profile. Writing the whole image replaces the card contents. A dedicated splash card boots independently from NAND. To time it, start `python3 -B bootloader/lab_cycle.py --splash frame --log build/splash/cold.log` before applying power. Use a new log path for each run.

Six consecutive native PoE starts reached the estimated splash backlight at 1.445–1.447 s, kernel handoff at 1.518–1.520 s, first complete link frame at 3.441–3.453 s and carrier at 6.402–6.414 s. Times start at the first DDR banner and exclude PoE negotiation. The previous non-splash SD image reached its first frame at 3.76 s.

## Ownership and failure handling

1. The ARM checks that the E907 and SPI1 clock and reset registers are idle, copies the linked firmware into DDR and verifies it. The scratch area at `0x42000000..0x4200ffff` is between the media buffer and the DTB. The ARM accesses the mailbox only outside its cached SD workload.
2. The E907 runs from PERI0 at a nominal 600 MHz. It resets the panel, decodes the run-length image and writes 240 × 320 RGB565 pixels through SPI1 at a nominal 2 MHz for SD or 6 MHz for NAND. It raises PD16 only after display-on, records its cycle count, publishes completion and parks. No extra firmware is needed after boot.
3. The fast SD route allows up to 500 ms for frame completion after selection. NAND checks the frame immediately. It asserts E907 reset, verifies reset readback and gates the E907 and SPI1 clocks before freeing the memory to Linux. If reset cannot be confirmed it stops to avoid two processors owning Linux RAM. If the frame is missing or incomplete, Linux uses its normal panel reset sequence.
4. Only a completed frame, a high backlight pin and a verified payload with the matching device tree allow the ARM to change `ethergull_splash=0` to `1` in the RAM copy of the DTB. The matching app then requests the GPIO lines high and overwrites the splash with its first link frame at 1 MHz, without blanking or resetting the panel. The existing Linux backlight marker now measures completion of that link frame when the splash was inherited.

A faster SD card can finish before the E907. In that case expect the normal Linux display startup. The panel has no readback wire on this bench. Firmware can check controller completion and GPIO state, while orientation, colors and flicker require a visual check.

## Reproduce without installing a bootloader

Use a dedicated persistent FEL development card with an Active profile. Build from the repository root using the usual ARM lab dependencies plus a native C compiler, a bare-metal RISC-V GCC with RV32 support, pyserial and Unicorn.

```sh
scripts/build-lab-kernel.sh
make -C bootloader splash-trial test-splash
```

Copy `build/upstream/images/fast/EGLAB.BIN` to the FAT root **under the name `EGSPLASH.BIN`** and check the copy. Leave the original `EGLAB.BIN` and `EGDEV.BIN` in place. The experiment only searches for the new file. Start in fresh FEL, use the current USB bus and device numbers and a new UART log path for each run.

```sh
python3 -B bootloader/fel_reset.py --device BUS:DEVICE --splash frame --log build/splash/first.log
```

For a failure drill, build with `make -C bootloader splash-trial SPLASH_TEST=-DSPLASH_TEST_STALL`. Repeat from fresh FEL with `--splash fallback` and another log name. This leaves the core in reset for the entire load. Rebuild normally after the drill. Both paths require the full Linux lab acceptance markers. The command only uploads to SRAM. No SD loader or NAND installation is part of this test.

## References

The register map and startup sequence were checked against 0b1000's [T153 clock driver](https://github.com/0b1000/linux-sun8i-t153/blob/sun8i-t153/7.3/drivers/clk/sunxi-ng/ccu-sun8i-t153.c) and [remote processor driver](https://github.com/0b1000/linux-sun8i-t153/blob/sun8i-t153/7.3/drivers/remoteproc/sun8i_t153_rproc.c). The board wiring and panel commands follow EtherGull's Lume driver and LCD application.

## FEL rehearsal results

Six normal trials of the handoff build passed, plus one forced fallback. Each trial started after a fresh PoE cycle into FEL. All intervals below start at the first DDR banner after the FEL upload. They exclude PoE negotiation, ROM startup and host USB transfer.

| Event | Six runs |
| --- | ---: |
| Estimated splash backlight | 1.625–1.626 s |
| ARM Linux handoff | 1.702–1.705 s |
| First complete link frame | 3.619–3.639 s |
| Ethernet carrier | 6.589–6.599 s |

The splash estimate combines the host timestamp of the E907 launch marker with the E907 cycle count at nominal 600 MHz. The operator confirmed the splash looked correct and stayed lit. Holding the E907 in reset gave a normal Linux first frame at 3.935 s and carrier at 6.596 s. One earlier prototype trial stopped after the 933 MHz training message before the DDR address test success marker, before E907 launch. The cause is unresolved. The splash has about 77 ms of margin on this card. The native SD runs above followed these rehearsals.

## NAND timing and compatibility

The 5.10 NAND loader uses the same verified DDR media selector and the same pixels as the SD build. NAND leaves about 0.92 s for the frame, so its splash alone uses a nominal 6 MHz SPI clock. The live display stays at 1 MHz. Compact run encoding and Thumb-2 C code keep the reset rehearsal below the existing 16 KiB FEL upload limit. Reset entry and the Linux handoff remain ARM instructions. The ARM holds the E907 in reset before Linux starts and leaves no permanent RAM reservation.

`scripts/build-splash-nand.sh /path/to/production-archive` builds a local candidate from the verified 5.10 archive and the existing kernel build directory. It replaces the display executable through an additional newc archive, preserves the four-core configuration and packages the kernel and direct DTB as route 2 in `build/splash-nand/boot.eg01`. The build does not write flash. Preserve a copy of the existing production artifacts. The EG01 bundle requires EtherGull's selector. Use the original Android container for factory U-Boot evaluation.

The standalone SD loader looks for `EGSPLASH.BIN`. The NAND selector still checks `EGDEV.BIN` first, then UBI volume 4. A valid older Android payload can still boot through the pinned selector. Linux performs a full panel reset if the matching handoff token is absent. To rehearse from fresh FEL use `bootloader/fel_reset.py --nand-splash` with the same device and log options as above, with no SD override.

After building the SD test assets, the regular DDR selector and the NAND candidate, run the host checks with the original production archive containing `boot.img` and `ddr-media.bin`.

```sh
make -C bootloader test-splash-nand PINS=/path/to/production-archive
```

To time an installed build, run `python3 -B bootloader/lab_cycle.py --nand --splash frame --log build/splash-nand/cold.log` before applying power. Use a new log file and remove any SD boot image or override. See the [native NAND results](../../docs/development-image.md#nand-splash).
