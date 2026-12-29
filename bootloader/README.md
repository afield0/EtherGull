# EtherGull free bootloader for the Luckfox Lume T153

EtherGull’s [GPL-2.0-only](../LICENSE) first stage boots Linux directly from microSD on the Allwinner T153. The board’s BootROM loads the 64 KiB `direct.bin` into SRAM. The standalone path runs without a serial console, host computer, factory Boot0 or U-Boot. It has passed cold starts on USB and PoE.

**Start with [standalone microSD](#standalone-microsd-experiment).** The card keeps the factory NAND installation intact. Power off and remove it to return to the installed system. The NAND loader remains a read-only prototype.

## From reset to Linux

| Stage | Implementation |
| --- | --- |
| Enter SRAM | [Image builder](image.py) packages the eGON header. [ARM startup](entry.S) sets the stack and clears BSS. |
| Bring up 128 MiB | [DDR3 initialization](ddr.c) configures clocks, controller and PHY, trains the active byte lanes and checks memory before use. |
| Find the kernel | [SD reader](sd.c) follows FAT32 cluster chains. The [combined selector](selection.c) adds a development override and a [read-only SPI NAND reader](nand.c) for the bench board. |
| Start Linux | [Boot code](boot_sd.c) checks the loaded image and passes the device tree to the [ARM kernel entry](linux-entry.S). |

## Where the time went

![Cache comparison in FEL. NAND loading dropped from 6.99 to 1.76 seconds and SD loading from 7.37 to 2.17 seconds.](../docs/bootloader-timing.svg)

At a fixed 1,008 MHz CPU and 480 MHz DDR3 clock, the [cache experiment](cache.S) cut the NAND check and unpack step from 4.23 s to 0.13 s. The full loader workload also benefited from faster memory copies. Increasing DDR3 to 933 MHz changed the cached NAND result by only 4 ms.

These figures cover kernel and device tree staging in FEL. They exclude Linux startup and apply to the experimental RAM helper. The standalone image uses the conservative 480 MHz DDR profile with data caching off.

[Reproduce the benchmarks](#ram-caching-and-media-benchmarks) · [Read the cold-start investigation](#cold-start-investigation) · [Run the emulator](#execute-in-an-emulator)

## Permanent NAND prototype

**Read-only hardware tests. No NAND writer or migration is included.** Run `make -C bootloader test-selection` after building the OS. This produces three separate artifacts.

| File | Role |
| --- | --- |
| `build/bootloader/permanent.bin` | Experimental first stage that checks SD before reading the installed kernel |
| `build/EGDEV.BIN` | FAT32 root file for kernel development on a board running the free NAND loader |
| `build/ethergull-nand.bin` | Proposed logical boot volume payload, never a raw flash image |

The permanent loader reads the first MBR FAT32 partition for `EGDEV.BIN`. The EG01 header includes a route ID, DTB length, kernel length and CRC32 covering metadata and both payloads. The build tags the direct device tree with `ethergull_source=nand-sd` or `ethergull_source=nand`. A missing card, config-only card, failed read, bad checksum, invalid size or wrong image type causes the loader to try NAND. If neither is usable, the loader stops. CRC detects accidental damage. Only use trusted development media. A kernel failure after handoff requires removal of the development card and a restart.

The reader targets only the bench W25N02KV geometry. It checks the spare markers, UBI erase-counter and volume headers and their CRCs, then orders the logical blocks of dynamic volume 4 in the sys partition. An ambiguous mapping requires recovery. This is a read-only subset of UBI. The baseline `permanent.bin` accepts EG01 only. The optional `compat.bin` can instead load specifically pinned Android v2 EtherGull images from the same volume. The build extracts the layout and CRC32 of each reference, retains the existing kernel and derives the no-monitor device tree from the board tree using a generated copy recipe. No factory executable is added to the new loader. This is an integrity check for trusted media, not signature verification. The current Android fallback contains the earlier LCD app, so it cannot display the new boot label.

### Read-only NAND verification

The board's 73 mapped boot volume blocks produced all 9,144,320 bytes of the previously installed EtherGull image. Its SHA256 matched `8bf81d3c92292679943d36ed64db7b301a52c31a3ac1db782858a09cb2b1aad9`. The independent local copy is in the ignored recovery directory. This comparison covers the logical boot payload, not a dump of every UBI volume.

Set `REFERENCE` to an absolute path for the exact installed EtherGull `boot.img` and `DEVICE` to the current USB bus:device. Start with the card removed. Use fresh FEL sessions when changing RAM helpers. The first combined test after the audit stopped responding before the serial banner.

```sh
make -C bootloader audit test-compat rehearse-selection REFERENCE="$REFERENCE"
python3 -B bootloader/install.py --device "$DEVICE" init
python3 -B bootloader/install.py --device "$DEVICE" audit --reference "$REFERENCE"
```

After a fresh FEL reset, update `DEVICE`, run `init` again and run the selection check. This returns to FEL before Linux entry. It compares every byte of the staged DTB and kernel with the expected build. Omit `--console` to use a conservative delay instead of watching the UART. Use a fresh session for other storage helpers. The final Linux launcher runs at a separate address.

```sh
python3 -B bootloader/install.py --device "$DEVICE" select --expect nand --reference "$REFERENCE" --console /dev/ttyUSB0
```

After the NAND check returns to FEL, insert the verified card with `EGDEV.BIN` without resetting the board. Repeat with the same selector and a different expected source. The explicit expectation makes a silent NAND fallback fail the SD test.

```sh
python3 -B bootloader/install.py --device "$DEVICE" select --expect sd --console /dev/ttyUSB0
```

Both checks passed on the bench Lume in the same FEL session on 2026-12-29. USB readback matched every byte of both staged payloads in each run. The original selector took 42.85 s without a card and 19.07 s with the development bundle. These times include the UART polling interval and exclude USB readback and Linux startup.

The optimized selector ran in the same FEL session for both media on 2026-12-29. Each staged kernel and device tree matched the reference files byte for byte. The SD run completed without a one-bit retry.

| Selection path | Original | Optimized | Time saved |
| --- | ---: | ---: | ---: |
| No card, pinned NAND image | 42.85 s | 10.55 s on both runs | 75% |
| Development card, EGDEV.BIN | 19.07 s | 8.80 s | 54% |

These are selection and staging measurements in a prepared FEL session. Cold-start DDR initialization and time to the first LCD frame are outside the timed interval. The card's standalone loader and the installed NAND boot stages remain unchanged.

To continue from a successful SD selection in that same session, run

```sh
python3 -B bootloader/install.py --device "$DEVICE" boot-selected --expect sd --console /dev/ttyUSB0
```

This deliberate one-way handoff rechecks both payloads and controller state, changes only the source label in the RAM device tree and runs the verified launcher. The serial trace goes to `build/bootloader/selected-serial.log`. Linux 5.10.198-ethergull reached login and the LCD app reported `DEV 965D6EA1` and `FEL / SD`. This exercise leaves the installed boot stages and card intact.

The combined reader tries four-bit SD with CMD18 and automatic stop within each FAT cluster. A failed transfer gets a fresh one-bit CMD17 attempt. The SPI NAND reader uses the 24 MHz oscillator, 64-byte FIFO transactions and main-area-only data reads while keeping the bad-block marker checks on header pages. Large images use a byte-wise CRC table. Run `make -C bootloader test-override REFERENCE="$REFERENCE"` with Unicorn installed to exercise the ARM reader across fragmented clusters and inject a failed transfer.

| Card state | Selected source | Selection and staging | Kernel bytes | DTB bytes |
| --- | --- | ---: | ---: | ---: |
| Absent | Installed NAND image | 42.85 s | 9,028,696 | 110,935 |
| Inserted with valid `EGDEV.BIN` | Development SD image | 19.07 s | 9,029,272 | 110,935 |

The selector ran from DRAM and returned to FEL without entering Linux or writing flash. The times exclude USB readback and Linux startup. Inserting the card after the ROM entered FEL isolated the override test from the card's own sector-16 loader. This does not verify a cold start from a free loader installed in NAND.

The host tests compile the selection code and supply the real bundles with simulated, reordered UBI pages. They cover development precedence, fallback, truncation, data corruption, bad block markers, duplicate mappings and missing blocks. They do not test hardware timing, ROM loading from NAND or recovery from an interrupted flash.

### Read-only SPI NAND timing experiment

Use a fresh FEL session with the card removed. The benchmark requires the exact installed Android-format EtherGull image as an absolute path in `REFERENCE`. It runs one RAM helper for all four modes and leaves the board in FEL. Run the host test with Unicorn installed.

```sh
make -C bootloader test-nand-bench REFERENCE="$REFERENCE"
python3 -B bootloader/install.py --device "$DEVICE" init
python3 -B bootloader/install.py --device "$DEVICE" nand-bench --reference "$REFERENCE" --console /dev/ttyUSB0
```

Bench Lume, W25N02KV, 2026-12-29. Each row is one pass. All four USB readbacks matched the complete 9,144,320-byte reference image. Times in seconds come from host timestamps on serial markers, so small differences can include UART and host scheduling jitter. Each total covers the UBI scan through the verified, unpacked kernel and device tree. USB readback, DDR initialization, card probing and Linux startup are outside the timed interval.

| SPI module clock | Cache data lanes | UBI scan | Read and stage | Check and unpack | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| 12 MHz | 1 | 0.546 | 8.439 | 4.957 | 13.943 |
| 12 MHz | 4 | 0.419 | 3.882 | 4.959 | 9.260 |
| 24 MHz | 1 | 0.433 | 5.095 | 4.958 | 10.485 |
| 24 MHz | 4 | 0.369 | 2.821 | 4.956 | 8.146 |

The benchmark selects the 24 MHz oscillator with a divisor of one or two. Quad output uses opcode `0x6b` with a single-lane command, column and dummy byte, followed by 64 bytes on four lanes. ID, feature, page-to-cache and bad-block marker reads remain single-lane. It refuses quad reads if WP-E is set and never changes protection or ECC. The standard loader retains single-lane reads. At 24 MHz quad, checking and unpacking consumed about 61% of total time.

### CPU PLL experiment in FEL

The Lume's factory U-Boot log reports 1,008 MHz. The ROM left the CPU at 480 MHz in the tested USB session. The separate `cpu-clock` action changes the running CPU clock until reset. The regular boot images keep their existing clock behavior.

Start a fresh FEL session without a card. Use the same helper binary throughout. Reset into FEL before using `audit` or replacing the helper at the same address. Replacing live code in an earlier session left USB unresponsive.

```sh
make -C bootloader test-cpu-clock test-nand-bench REFERENCE="$REFERENCE"
python3 -B bootloader/install.py --device "$DEVICE" init
for mhz in 480 720 1008; do
    python3 -B bootloader/install.py --device "$DEVICE" cpu-clock --mhz "$mhz" || break
done
```

Check that all three measurements passed before repeating the NAND benchmark above. Use `cpu-clock --mhz 480` to return to the original rate. The counter probe measures core cycles against the 24 MHz physical timer. The bench readings were 480.00, 720.00 and 1008.00 MHz.

The helper checks the cluster source and divider at `0x08140018` and `0x08140020`, the PLL at `0x02002340` and the PB13 regulator pin. It requires an undriven pin without pulls and leaves the supply and dividers alone. The actual rail voltage was not measured. The helper switches to the oscillator, requests a PLL multiplier update and checks for stable lock before reconnecting the CPU. A lock timeout triggers an attempt to restore the prior multiplier. If both attempts fail, the CPU stays on the oscillator pending reset. These failure cases were tested in simulation.

| SPI clock | Data lanes | Total at 480 MHz | Total at 1,008 MHz |
| --- | ---: | ---: | ---: |
| 12 MHz | 1 | 13.943 s | 12.925 s |
| 12 MHz | 4 | 9.260 s | 8.239 s |
| 24 MHz | 1 | 10.485 s | 9.436 s |
| 24 MHz | 4 | 8.146 s | 7.096 s |

At 1,008 MHz the 24 MHz quad pass spent 0.336 s scanning, 2.528 s reading and 4.232 s checking and unpacking. These are single-pass timings using the same RAM benchmark. They exclude Linux startup.

### RAM, caching and media benchmarks

These opt-in experiments use a USB-powered Lume in FEL. They overwrite scratch RAM and leave both storage devices unchanged. Use the installed Android image as `REFERENCE` and build with Unicorn on the Python path.

```sh
make -C bootloader emulate test-cpu-clock test-performance REFERENCE="$REFERENCE"
```

Start with a fresh FEL reset and the card removed. For the original DDR profile run `init`. For the 933 MHz experiment use `init933 --console /dev/ttyUSB0` instead. This second option overwrites **all 128 MiB of DRAM**. Reset between profiles. Run the clock checks above to match the CPU speed across experiments. The following commands assume a prepared session.

```sh
lume_benchmark() {
    python3 -B bootloader/install.py --device "$DEVICE" performance \
        --console /dev/ttyUSB0 --reference "$REFERENCE" --workload "$@"
}
lume_benchmark ram
lume_benchmark ram --cache
lume_benchmark nand
lume_benchmark nand --cache
# Insert the development card without a reset before the last two commands.
lume_benchmark sd
lume_benchmark sd --cache
```

The helper uses the 24 MHz physical timer. The 8 MiB test measures sequential word writes, a sum of the source words and a copy between distinct windows. Rates count payload bytes once. The CPU checks every copied word and the host samples three 4 KiB regions after returning to FEL. Media timings include cache setup and shutdown and exclude the subsequent full USB comparison of the staged DTB and kernel. The NAND test reads the pinned Android image directly using quad output at 24 MHz. The SD test requires the combined selector to choose the EG01 card image.

With `--cache`, the Cortex-A7 gets temporary identity mappings for DDR and the PIO registers. The translation table is uncached and peripheral regions are execute-never Device memory. Unused sections fault. The helper invalidates caches before use, cleans and invalidates them before disabling translation, and restores the ROM control registers. Only use on the single active FEL core without DMA. The production boot paths still run uncached.

| DDR profile | Data cache | Write MiB/s | Read MiB/s | Copy MiB/s | Quad NAND | SD |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 480 MHz | Off | 295.74 | 21.03 | 11.84 | 6.986 s | 7.370 s |
| 480 MHz | On | 640.57 | 1010.55 | 561.15 | 1.761 s | 2.169 s |
| 933 MHz | Off | 295.74 | 29.79 | 15.89 | 5.505 s | 5.939 s |
| 933 MHz | On | 640.58 | 904.00 | 655.18 | 1.757 s | 2.027 s |

The CPU ran at 1,008 MHz. The table shows the first successful run of each combination on the same Lume with the same benchmark binary. The 933 MHz cached read rate ranged from 904.00 to 904.10 MiB/s over five runs. The corresponding copy rates ranged from 653.21 to 655.44 MiB/s. A separate USB readback of the last cached copy verified all 8 MiB after cache shutdown. Kernel decompression, Linux startup and the display are outside the measurements.

The faster DDR profile reduced uncached NAND loading by 1.48 seconds. With caching enabled it saved only 4 milliseconds in this pair of measurements. At 933 MHz the cached NAND pass spent 1.627 seconds scanning and reading, and 0.130 seconds checking and unpacking. A repeat cached load at 933 MHz took 1.758 seconds. All NAND runs matched the entire staged kernel and device tree over USB.

With the development card inserted without a reset, the 933 MHz SD run took 5.9393 s uncached and 2.0270 s cached, including setup and shutdown. Both runs selected the SD bundle and matched all 9,140,207 bytes of the staged kernel and device tree over USB. Compared with the 480 MHz profile, faster DDR saved 142 ms on the cached SD path.

### Two-stage DDR3 initialization

The separate `chain933.bin` trains at 480 MHz, checks sparse addresses, then reinitializes the controller and PHY from SRAM. The high profile uses a fractional PLL multiplier of 77.75 and a mux divisor of one. The board-specific refresh, timing, mode registers, delay taps and training settings change together. The nominal clock follows from the register configuration. This experiment does not measure the DDR pins or sweep reference voltages.

The host requests four sweeps of 32 blocks of 4 MiB each. Each address-derived fill spans all memory before verification. The second fill inverts the first. Only the final successful comparison allows the embedded DRAM execution probe to run. On a mismatch, the helper reports the first failing address. Reset into FEL after a failed test. The 480 MHz initializer remains available independently.

On 2026-12-29 the physical board passed both 128 MiB patterns at the nominal 933 MHz setting. It ran the embedded stage from DDR, returned the expected nonce and reached FEL with status `0x45470600`. The CPU later read back `0x600004d0` from the DDR PLL factor register and `0x80000000` from the clock multiplexer. This is a single-board bench result. Long-term stability and temperature margins are untested.

## Cold-start investigation

The original sector-16 build reached Linux after a software restart. After power removal, the USB-powered trace ended at `DDR3 start`, `bus`, `pll` in `build/cold-1798568439.log`. This locates the last observed execution before DDR training. It does not establish a power supply problem or confirm a PLL timeout.

The diagnostic build prints the bus clock, DRAM gate and peripheral PLL registers, followed by the initial PHY registers. It sequences DDR PLL enable and lock detection before ungating output. A timeout logs PLL register values and triggers one bounded retry. On USB cold start, both attempts timed out in `build/cold-1798568674.log`. The observed DDR0 control values were `0xa0000000` and `0xe8000000`, both without lock bit 28. Removing the card restored NAND boot.

The revised build adds the RTC setup observed in the factory MMIO trace at `0x070901f4`. On the USB cold start the register changed from `0x00004021` to `0x000040b4`. The PLL locked on the first attempt, DDR training and address checks passed, and the card supplied both `linux.dtb` and `zImage`. Linux reached login with no host upload. The local trace is `build/cold-1798568903.log`. The board read back loader SHA256 `3f06bd5e4817457a97ba352a3ba7535bdc11dab2abebee454c188e1068fd1270`.

The subsequent PoE boot repeated the same register transition and passed DDR training without a retry. The local trace is `build/cold-1798568975.log`. The operator observed 28–30 seconds to the first NO LINK screen. The LCD app started at kernel uptime 2.49 s and eth0 reported 1 Gbit/s full duplex at 7.42 s. DHCP, CDP, both public pings and HTTPS passed. Pre-kernel timestamps were not recorded.

The emulator exercises normal, retry and permanent failure paths and checks preservation of unrelated RTC fields. Verify on real hardware before installing any NAND boot code. To recover the NAND installation, remove power, take out the card and then reapply power.

## USB-only bring-up and NAND capture

From the repository root, build the tools and select the current FEL bus and device from `lsusb`. Hold FEL, press RESET and release FEL. The address can change on reset. No serial adapter is needed for these actions. If needed, append `--tool build/fel-tools/usr/bin/sunxi-fel --sudo` to the USB commands.

```sh
make -C bootloader test nand direct
python3 -B bootloader/install.py --device BUS:DEVICE init
python3 -B bootloader/install.py --device BUS:DEVICE backup --backup recovery/boot0-pages.bin
python3 -B bootloader/nand_plan.py recovery/nand-lume-BOARD/mtd0.bin --pages recovery/boot0-pages.bin
```

Run `init` only once per cold FEL session. It verifies the SRAM upload, DDR training result, DRAM code and fresh nonce over USB. The bench Lume passed this step and returned SPI NAND ID `ef aa 22` with configuration `18`. The first attempt to replace the ID probe with a larger reader in the same session timed out. Start fresh after rebuilding a helper.

The read-only backup helper is restricted to pages 0–511 on the W25N02KV. It compares two reads of 2,048 data bytes and 128 spare bytes per page with on-chip ECC enabled. On a fresh FEL session two controller-visible captures matched byte for byte, including spare data. The data area matched the existing MTD backup and all eight copies passed the offline audit. Preserve the original backup separately. The offline planner checks the existing factory copies and models replacing only the first 128 KiB block. No erase or program command is implemented. Seven retained copies cannot guarantee automatic fallback if a valid first image starts but hangs.

## Standalone microSD experiment

```sh
scripts/build-standalone-sd.sh
PYTHONPATH="$PWD/build/bootloader-test-deps" make -C bootloader test-direct
```

The builder creates `build/ethergull-sd.img` locally. It places the 64 KiB eGON image at sector 16 (8 KiB) and a FAT32 partition at sector 32768. The default profile is Active. The simulation substitutes DDR training, UART and SD controller access. It executes the compiled ARM FAT32 reader, compares both payloads and checks the Linux register handoff. The bench test used a larger FAT32 partition at the same start sector with the same loader and Linux payloads. The exact 256 MiB disk image has only been tested in simulation.

The local log `build/sd-autonomous.log` shows DDR training, address test, direct microSD banner, SDHC selection, both file loads and Linux login in order. There was no FEL upload during restart and no factory Boot0 or U-Boot banner. The loader checks file lengths and magic values. It does not authenticate media. Use trusted cards.

For a one-way rehearsal after USB `init`, insert a staged card with `felsd.dtb` and `zImage`, then run `python3 -B bootloader/install.py --device BUS:DEVICE rehearse`. This uploads the SD reader and handoff code to DRAM. Observe UART or the display independently. The FEL disconnect alone is insufficient evidence of a successful boot. The no-monitor tree uses one CPU. Never substitute the factory U-Boot tree `lume.dtb`.

## Build and check

Run from the EtherGull root. This directory needs Python 3, GNU Make and an ARM GCC/binutils toolchain. No target libc, SDK headers, vendor object files or factory binaries are inputs. The default compiler is the one installed by the EtherGull Buildroot build.

```sh
make -C bootloader test
python3 bootloader/image.py verify build/bootloader/stage1.bin
```

Use a separate output directory for each compiler. For example, with the SDK GCC 10.3 toolchain on PATH, run

```sh
make -C bootloader CROSS_COMPILE=arm-none-linux-gnueabihf- OUT=../build/bootloader-sdk test
```

The default build produces `stage1.elf` with symbols, `stage1.map`, an unsealed `stage1.raw` and the 65,536-byte `stage1.bin` in `build/bootloader/`. Only `stage1.bin` has a populated checksum. The build also produces the position-independent `probe.bin` and its symbol file `probe.elf`.

## Execute in an emulator

Six image checks and thirteen host transfer tests run without extra packages. Eight more tests execute linked ARM binaries using the optional Unicorn Python package.

```sh
python3 -m pip install --target build/bootloader-test-deps unicorn==2.1.4
PYTHONPATH="$PWD/build/bootloader-test-deps" make -C bootloader emulate
```

The startup test maps the 64 KiB image and mock clock, pin and UART register pages. It dirties BSS and enters in ARM System mode. It checks the supervisor stack, interrupt mask, register writes, transmitted bytes, status word and stop loop. The probe test runs at two addresses with only a 4 KiB page and UART registers mapped. It checks stack restoration, return codes, an unexpected line configuration and both transmit timeouts. Both suites passed with Buildroot GCC 15.3 and SDK GCC 10.3. The register model does not simulate clock timing or the BootROM.

## Phase 7 direct Linux boot

**Passed on the bench Lume on 2026-12-29.** The USB FEL path reached an EtherGull login without factory Boot0, U-Boot or a resident firmware monitor. The running kernel reported `5.10.198-ethergull` and CPU 0 online. The host still supplies the code and Linux files over USB. This test leaves NAND unchanged.

The default Active profile started the LCD application, which opened SPI1 and received CDP data. The operator confirmed the display worked in landscape. The kernel reported gigabit full duplex on eth1 at 7.58 seconds of kernel uptime. DHCP, both public ping checks and Microsoft HTTPS succeeded. The portal probe reported NONE. The local captures are `build/phase7-stage40.log`, `build/phase7-launch40.log` and `build/phase7-boot40.log`.

On this kernel, GPIO debug output alone cannot confirm the panel state. With `CONFIG_AW_PINCTRL_SUN8IW22_RTC=y` the pin driver inverts output read-back, while the main controller uses atomic set and clear writes. Check the screen visually before changing wiring or polarity.

### Bring-up notes

The first direct boot reached Linux in SVC mode on one CPU. Serial output stopped during SD initialization at 1.777 seconds. The initial capture is local in `build/phase7-mmc.log`. The revised test DTB disables the vendor `auto_print` switch that permits moving UART0 onto the card slot, keeps the SD driver available and disables CPU frequency scaling. The normal DTB in `out/` is unchanged.

With UART0 retained on PB9/PB10 the SD controller reached 400 kHz. The next failure was a kernel panic inside `sunxi_l3_cache_partition_init` at 2.19 seconds. The local trace in `build/phase7-l3.log` shows a monitor call with ID `0x8000ff51` and PC `0x429017a8`. The vendor L3 partition driver probes firmware directly, even when the DTB omits PSCI and OP-TEE. The FEL-only boot arguments now skip that initializer with `initcall_blacklist=sunxi_l3_cache_partition_init`. This relies on the current kernel's `CONFIG_KALLSYMS=y` and the exact initializer name.

Start in a fresh FEL session with a USB data cable and a separate 115200 TTL console. Close other serial clients. Use the same USB address for both commands. Run the second command only after the first succeeds. A reset between commands discards the staged kernel.

```sh
python3 bootloader/fel_test.py --device BUS:DEVICE --soc 1922 --port /dev/ttyUSB0 --chain --prepare-linux
python3 bootloader/fel_test.py --device BUS:DEVICE --soc 1922 --port /dev/ttyUSB0 --boot-linux
```

The host checks the controller and peripheral state, compares all kernel bytes in RAM with the manifest-verified zImage, then refreshes and verifies the test tree and launcher. The launcher at `0x44001000` checks CPU state and both headers, prints a UART marker and holds the USB0 device controller in reset. **USB FEL disconnects by design.** The launcher hands control to Linux with the embedded initramfs. Normal EtherGull network profile behavior applies if userspace starts.

The latest capture is in `build/bootloader/linux-serial.log`. Confirmation requires the launch marker, test kernel command line and login prompt in order without a panic or factory restart. Reset with FEL released to resume the installed image, or hold FEL during reset for a new RAM test.

## Phase 6 direct SRAM-to-DRAM call

**Passed on the bench Lume from a fresh FEL reset.** With DDR3 initially held in reset, the 4,716-byte combined image trained memory, ran the embedded second stage and returned to FEL. The UART reported entry `0x44000000` and SP `0x44000ff8`. The nonce matched, both stages reported success and the host verified the restored SRAM pages. The local capture is `build/phase6-fel38.log`.

The subsequent USB read-back matched all 110,807 bytes of the test DTB at `0x43000000` and all 9,028,696 bytes of the kernel at `0x43100000`. FEL still answered a version query. Linux was staged only. Resetting the board discards this setup.

`chain.bin` embeds the exact `stage2.bin` in an 8 KiB SRAM window. Start with a fresh FEL reset as described in Phase 3. A previous DDR test leaves the controller active, so reset before each chain run. Run from the repository root with the current bus and device numbers.

```sh
python3 bootloader/fel_test.py --device BUS:DEVICE --soc 1922 --port /dev/ttyUSB0 --chain
```

The host uploads only the combined image and a fresh nonce to SRAM. One FEL execution at `0x48000` initializes DDR3 and checks 27 memory locations. The SRAM code requires the MMU and data cache off, copies the embedded program to `0x44000000`, compares every byte and synchronizes the instruction cache. It calls the DRAM entry, checks its result and returns to the ROM. The host checks the UART transcript, restores the original two SRAM pages and verifies the DRAM code, nonce and result. The DDR3 controller and test data stay active. The DRAM page occupies the board's idle ARM RTOS reservation during this FEL experiment. Do not run alongside another OS.

| Result address | Meaning |
| --- | --- |
| `0x49bfc` | Phase 4 error or `0x45470600` plus the chain step. Step 1 checks CPU state and size, 2 copies the program, 3 calls it and 0 indicates success. |
| `0x44000bfc` | Phase 5 result. Expected `0x45470500`. |

### Linux handoff preparation

Build the normal `out/` files first. Use the kernel build's `fdtget` and `fdtput` in `build/deps/usr/bin` or install the device-tree compiler utilities on PATH. The following offline check uses Unicorn and stops before executing the kernel.

```sh
PYTHONPATH="$PWD/build/bootloader-test-deps" make -C bootloader linux-plan
```

Append `--prepare-linux` to the `--chain` command to stage both files over USB after the program returns. This writes and verifies a separate `build/bootloader/fel.dtb` at `0x43000000` and the manifest-checked `out/zImage` at `0x43100000`. The kernel has its initramfs built in. The test tree selects one CPU, removes the PSCI and OP-TEE firmware interfaces and sets boot arguments without changing the normal image. The host rejects staging overlaps with device-tree reservations.

The shared ARM entry stub sets r0 to zero, r1 to all ones and r2 to the DTB address, masks IRQ and FIQ, selects SVC mode and branches to the zImage address. The Phase 6 rehearsal stops at this branch. Only Phase 7 uses the stub on the board.

## Phase 5 execution from DRAM

**Two consecutive runs passed on the bench Lume without a reset between them.** The BootROM called our 552-byte ARM program in DDR3 and received control back. Each run produced a different matching host nonce and returned status `0x45470500`. The host restored and verified the full 4 KiB page both times. FEL still answered a version query after the second run. Local captures are in `build/phase5-dram.log` and `build/phase5-repeat.log`.

Use the Phase 3 USB setup and Phase 4 `--ddr` test below. Stay in FEL and keep the TTL console connected. The probe accepts either the sparse Phase 4 pattern or the page left by a successful `--usb-sweep`. Use the current USB address and substitute your TTL port.

```sh
python3 bootloader/fel_test.py --device BUS:DEVICE --soc 1922 --port /dev/ttyUSB0 --stage2
```

The host checks the controller, training flags, UART line control and original memory pattern before staging `stage2.bin`. The ARM wrapper derives the entry address from the program counter, saves the caller's stack pointer and return address on its own stack, clears the status word and passes the entry and current stack addresses to C. The host requires a fresh matching UART line and success word. A captured example follows.

```text
EtherGull stage2 DRAM entry=44000000 sp=44000ff8 nonce=b9abd3ff
```

| Address | Contents |
| --- | --- |
| `0x44000000` | ARM entry and linked program |
| `0x44000bf8` | Random 32-bit value supplied by the host |
| `0x44000bfc` | Result, ending in 00 for success, 01 for layout failure or 02 for UART failure |
| `0x44000c00–0x44000fff` | 1 KiB descending stack |

This verifies fetching instructions, using a stack and returning from DRAM. FEL supplies the initial CPU state and starts the program. A direct handoff from our SRAM initializer and the Linux boot protocol remain separate milestones.

## Phase 4 DDR3 experiment

**DDR3 initialization and sparse read-back passed on three separate FEL resets of the bench Lume.** After a fresh FEL reset the revised 4 KiB transfer sequence returned status `0x45470400`, restored both SRAM pages and verified all 27 DDR3 words over USB. The controller reported normal mode and neither byte lane reported an error. The 480 MHz rate is the target of the clock configuration. It has not been measured externally.

The independent `ddr.bin` targets the Lume's single-rank 128 MiB x16 DDR3 with a 480 MHz starting profile. The factory boot log reports the final 933 MHz rate and geometry `0x30da`. Timing, pin routing and calibration settings were inferred from black-box MMIO observations of the local factory backup in an offline emulator, the board configuration and Linux clock definitions. The build does not link a factory library. The default initializer stops at this profile. The optional two-stage experiment above has a separate SRAM image.

Use a fresh FEL reset and the prerequisites below. **Never run this under U-Boot or with live DRAM contents.** This test reconfigures clocks, pads and the memory controller and overwrites DDR test locations. To run the bench test with the current USB address substituted, use

```sh
python3 bootloader/fel_test.py --device BUS:DEVICE --soc 1922 --port /dev/ttyUSB0 --ddr
```

The probe occupies `0x48000–0x49fff` with a descending 1 KiB stack. The last checkpoint at `0x49bfc` is `0x45470400` plus the step number. Step 1 is UART, 2 clocks, 3 controller and pads, 4 DFI handshake and mode registers, 5 PHY training, 6 memory comparison and 0 success. A stalled bus access can still require RESET even though all polling loops are bounded.

The ARM probe keeps 27 distinct address-dependent words live across two complementary passes. It checks both endpoints and every word address bit. After return, the host verifies the original SRAM contents and independently reads the 27 final words over USB. This is a sparse alias check.

### Full-range memory check

**Passed on 2026-12-29.** The direct USB sweep verified all 134,217,728 bytes from `0x40000000` through `0x47ffffff` with zero mismatches. FEL still answered the version query after the sweep. Controller status at `0x03120004` was `1` and lane status at `0x03131040` was `0`. Local logs are in `build/phase4-init37.log` and `build/phase4-usb37.log`. This was one full pass at the initial clock profile. The factory 933 MHz profile remains untested by this implementation.

Immediately after a successful `--ddr` run, substitute `--usb-sweep` for `--ddr` in the same command. **This overwrites the entire 128 MiB.** The host checks all 27 test words again, writes a different reproducible byte pattern for each MiB, then reads and compares every byte through FEL. Writing the entire range first lets the comparison detect aliasing across blocks. This does not exercise CPU execution from DRAM.

The experimental `--memtest` path launches a second SRAM program after the initializer. Both the original whole-memory run and the revised 4 MiB version left FEL unresponsive. The latter produced no UART checkpoint for the first block. Neither result establishes a memory fault. Use the USB test for now. If FEL stops responding, hold FEL while resetting the board before repeating initialization.

The emulator checks control flow and failure paths with simulated peripheral responses and cannot validate electrical timing.

## Phase 3 USB FEL test

The separate `fel.bin` calls the same C entry and UART initialization as `stage1.bin`. Its ARM wrapper clears BSS, preserves the ROM's stack and CPU mode and returns to the ROM. The test assumes the T153 USB loader destination observed at offset `0x20` in the factory FES1 public header. Neither the factory payload nor its header is linked into this build.

| SRAM | Use |
| --- | --- |
| `0x48000–0x48bfb` | Entry, code, constants and padding |
| `0x48bfc–0x48bff` | Result word |
| `0x48c00–0x48fff` | Descending stack |

The FEL wrapper has passed emulation with only this page and the required peripheral pages mapped. **Physical FEL execution passed twice on the Lume on 2026-12-29.** The 460-byte image initialized UART0 and printed `EtherGull stage1 UART0 OK` at 115200 baud. Each run returned to FEL with status `0x45470200` and verified the restored 4 KiB page. The ROM still answered a version query afterward. USB FEL execution does not test the NAND header or NAND boot selection.

1. Use the [Lume FEL button](https://www.luckfox.com/Luckfox-Lume) with USB data and 115200 TTL connected. Hold FEL while pressing RESET and release FEL. Close any serial terminal and flashing utility.
2. Identify the board with `lsusb -d 1f3a:efe8` and `sunxi-fel -d BUS:DEVICE version`. Confirm the physical Lume and expected SoC before writing. The USB ID is shared across Allwinner boards. A generic FEL version response alone cannot identify the board.
3. Run the test below from the project root with pyserial and sunxi-tools installed. Substitute the decimal USB bus and device numbers, and the TTL port. Use `--tool` for a local sunxi-fel executable. If USB permissions require it, `--sudo` runs only the trusted FEL executable via `sudo -n`.

```sh
python3 bootloader/fel_test.py --device BUS:DEVICE --soc 1922 --port /dev/ttyUSB0
```

The bench ROM reported SoC ID `0x1922` and scratchpad `0x68000`. Debian sunxi-fel 1.4.2 reports this chip as unknown. Its warning contaminates stdout dumps, so the host uses file-based reads.

The host checks two snapshots for stability, stages the code and a fresh result sentinel, compares the full page before execution, then reads the result and restores the original page after return. Success requires `0x45470200` and the UART banner. This test changes volatile UART and clock settings. If USB drops or the ROM fails to return, restoration cannot be guaranteed. Press RESET with FEL released to resume normal boot. No flash command is used.

## Phase 2 bench result and scope

On the Lume, U-Boot's first ARM section descriptor was `0x00000c12` (execute-never). Leave that mapping intact. The bench test ran the 200-byte probe in DRAM at `0x43000000`, with its stack descending from `0x43001000`. The probe inherits the working 115200 8N1 console and writes only its stack and UART0 transmit register. It returned normally.

```text
=> go 43000000
## Starting application at 0x43000000 ...
EtherGull stage1 UART0 OK
## Application terminated, rc = 0x0
=>
```

To repeat on the same board, stop at the U-Boot prompt, confirm `fdt print / model` shows Luckfox Lume and check `bdinfo` against the [RAM staging procedure](../docs/development-image.md). The entire 4 KiB page must be free and executable. Run the following from the project root with pyserial installed and the serial terminal closed. This overwrites the RAM staging slot used by the development DTB. Reload that DTB before any manual Linux boot.

```sh
python3 - <<'PY'
from pathlib import Path
import runpy
import serial

stage = runpy.run_path("scripts/stage-ram.py")
command = stage["command"]
data = Path("build/bootloader/probe.bin").read_bytes()
with serial.Serial("/dev/ttyUSB0", 115200, timeout=5, exclusive=True) as port:
    require = stage["require"]
    require(b"Luckfox Lume" in command(port, "fdt print / model"), "Check board")
    info = command(port, "bdinfo")
    require(all(x in info for x in (b"0x40000000", b"0x08000000", b"0x44e18000")), "Check RAM")
    require(0 < len(data) <= 3072, "Check probe size")
    stage["send"](port, 0x43000000, data)  # XMODEM and read-back CRC32
    print(command(port, "go 43000000").decode())
PY
```

Use `reset` at the returned prompt for normal boot. The bench unit resumed EtherGull Linux with the LCD process running and eth1 at 1000 Mb/s. Phase 3 above tests UART initialization from physical SRAM via FEL. Never use `go` on `stage1.bin`, which changes CPU mode and has no return path.

## Layout

The public header values follow the first 48 bytes observed in the bench unit's factory NAND backup, with a checksum specific to this payload. The assembler emits a real branch relocation. The linker fixes both addresses, and the packager rejects a misplaced branch before padding or sealing. The eGON checksum sums little-endian words modulo 2³² with the checksum word initialized to `0x5f0a6c39`.

| Address | Contents |
| --- | --- |
| `0x40000` | ARM branch followed by the eGON.BT0 public header |
| `0x40030–0x40aff` | Reserved, zero-filled. No DRAM parameters yet. |
| `0x40b00` | Reset code, then C code and state |
| `0x4f000–0x4ffff` | Reserved stack space, descending from `0x50000` |

The C entry records `0x4547ffff` on a BSS failure or `0x45470101` before starting UART initialization. It selects the 24 MHz oscillator, enables UART0, routes PB9/PB10 and sets divisor 13 for nominal 115200 baud. After transmission, `stage_status` is `0x45470200` plus the result below. The probe returns the same result directly.

| Result | Meaning |
| --- | --- |
| 0 | Banner sent and transmitter drained |
| 1 | Unexpected line control or divisor latch inaccessible |
| 2 | Timed out waiting for the transmit register |
| 3 | Timed out draining the transmitter |
