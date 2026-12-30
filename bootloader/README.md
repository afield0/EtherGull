# EtherGull free bootloader for the Luckfox Lume T153

EtherGull’s [GPL-2.0-only](../LICENSE) first stage boots Linux directly from SPI NAND or microSD on the Allwinner T153. The chip’s BootROM loads a 64 KiB image into SRAM. The loader initializes DDR3 and jumps to Linux without factory Boot0, OP-TEE or U-Boot. Linux starts the other three cores through the [native T153 CPU method](lume_smp.h).

[Compare the factory and free boot paths](../README.md#free-bootloader-performance) · [See the installed NAND timings](../docs/development-image.md#nand-splash) · [Measure a restart](#comparing-serial-boot-milestones)

**Start with [standalone microSD](#standalone-microsd-experiment).** The card keeps the factory NAND installation intact. Power off and remove it to return to the installed system. The separate FEL updater is restricted to the bench NAND layout. The boot path only reads media.

## Building without the Luckfox SDK

Run [the upstream build](../README.md#build-and-test) from the project root. The standalone card uses `build/splash/ddr-card.bin`. To rebuild the NAND loader alone with the ARM and RISC-V tools available, run `make -C bootloader upstream-nand`. This links an EG01-only selector without the compatibility header, archived Android images or factory files. The new loader is in `build/upstream-nand/`, separate from `build/splash-nand/` used for the earlier installation. Test the matched SD and NAND artifacts with `scripts/test-lume.sh`. The `fel_reset.py --upstream-nand` option selects this new loader for a RAM rehearsal on a compatible board that already has a 6.18 EG01 volume. It does not install the loader.

## Clock and storage trials

The 6.18 SD and splash NAND targets use a 1,008 MHz CPU and 480 MHz DDR3. A mixed-copy trial at 933 MHz DDR3 failed at 1,200 MHz CPU. Another at 1,008 MHz CPU found one byte differing by 0x04 in 800 copies, even after re-centering both lanes. Source hashes still matched. Boot-time validation alone cannot detect this intermittent failure. Keep the calibrator for RAM experiments. The `calibrated-nand` target compresses only the FEL rehearsal body with LZ4 to fit the SRAM upload window.

With DDR3 fixed at 480 MHz, two FEL starts of the same SD kernel gave these results from the first DDR banner. Each passed 800 byte comparisons across four workers.

| CPU | Time for 50 copy/CRC checks | Link frame |
| --- | ---: | ---: |
| 1,008 MHz | 6.69–6.70 s | 3.215 s |
| 1,200 MHz | 5.85 s | 3.172 s |

The opt-in `CPU_TRIAL_1200` build checks SID speed code 0x26. The BSP vf0602 table lists 900 mV at 1,008 MHz and 1,000 mV at 1,200 MHz. We neither measured nor changed the core voltage. A passing short run does not qualify this setting for continuous use.

The lab SD reader now clocks four-bit transfers at 25 MHz, combines consecutive FAT clusters up to 64 KiB and retains the one-bit 12 MHz retry. A 7.06 MB payload took 0.628 s versus 1.413 s on the previous path. The 8.25 MB LZ4 image took 0.733 s. These reads use programmed I/O. The ARM waits up to 500 ms for the E907 to finish the splash if the SD read finishes early. LCD wiring and SPI rates are unchanged.

## Factory DDR calibration

On this bench Lume the original Luckfox Boot0 uses a saved NAND boot parameter page. The live read-only `boot_param` partition matched the original backup and the ID in the record matched the board. The boot log reports Boot0 0a84c8b0, DDR3 at 933 MHz, geometry 0x30da and a 128 MiB simple test pass. The full record is board-specific. Keep it private with the recovery backup.

An earlier offline trace lacked a valid parameter page and entered software training, including a read-reference sweep. That trace cannot establish how the saved settings are applied during a normal boot. Replaying the local Boot0 backup in an ARM emulator with its original 2 KiB parameter page and matching board ID instead produced the same DDR geometry and status as the hardware log. The trace went directly to the 933 MHz profile. The GPL 933 MHz experiment trains at 480 MHz first. These are emulated writes, with simulated status and completion bits, not measurements of pin timing.

| Setting | Factory with saved page | GPL 933 MHz experiment |
| --- | --- | --- |
| DDR PLL multiplier word | `600004d0` | `600004d0` |
| Controller timing 0 and refresh | `0e181f12`, `003800a4` | same |
| PHY reference fields at offsets 0x2010 and 0x2014 | 0x45, 0x43 | 0x40, 0x40 |
| Lane register +0x44 | 0x93, 0x95 | 0x94, 0x94 |
| Lane registers +0x4c and +0x50 | 0x19, 0x17 | 0x1c, 0x1c |
| Per-bit settings | Saved calibration for each byte lane | Fixed defaults |

Comparing the final written values in the DDR controller and PHY range yielded 222 matches among 242 addresses. All 20 differences were in the PHY. One difference at 0x03130200 includes a simulated lock bit. The saved settings also change 0x03133064 and the lane delay words. Repeated differences of 0x20 in odd bytes are consistent with a marginal data path but do not identify a physical pin without verifying the routing.

### RAM-only calibration trial

A private FEL build applied this board's saved reference, delay and per-bit settings only during the 933 MHz step. It retained the GPL loader's initial 480 MHz training. The emulated final values matched at 241 of 242 addresses, with only the simulated lock bit differing. No vendor executable was included in the test loader.

On hardware the SRAM test wrote and verified two complementary address-derived patterns over all 128 MiB. The same Linux 6.18.71 kernel ran on four cores at 1,008 MHz for both profiles. Two different EG01 images were held in RAM and checked against host SHA-256 digests before and after each workload. Each pair of workers ran [25 copy and CRC checks per image](../experimental/lume/check-copies.sh). Four-worker runs launched two pairs concurrently.

| DDR profile | Two workers | Seconds per 50 checks | Four workers |
| --- | ---: | ---: | ---: |
| 480 MHz SD baseline | 150/150 | 6.70, 6.69, 6.69 | untested |
| 933 MHz calibrated FEL, full sweep | 150/150 | 6.24, 6.24, 6.24 | 300/300 |
| 933 MHz calibrated FEL, fresh training without sweep | 150/150 | 6.24, 6.23, 6.24 | 300/300 |

All 900 calibrated checks passed over two software resets into FEL. The four-worker runs peaked at 58.6 °C CPU and 60.3 °C DDR on the first boot and 54.8 °C CPU and 56.4 °C DDR on the second. Timings include process startup, copying and CRC computation. They do not measure raw DDR bandwidth.

The calibration fields changed together, so the contribution of each field remains unknown. The installed 5.10 NAND loader was unchanged.

### Automatic calibration on the 6.18 SD images

With `LAB_DDR=-DDDR_CAL`, both `lab-card` and `splash-trial` start at 480 MHz, retry the initial address test once with fresh training if necessary, then target 933 MHz. The bootloader and stack remain in SRAM. The SD loader reads one 2 KiB SPI NAND page at offset 0x700000, without writing to NAND. The [record decoder](ddr_record.h) checks the page sum, signature, chip ID, known DDR3 profile and value ranges. The sum detects corruption but provides no authentication. A valid record supplies the reference voltages, command/address delay and per-bit delays. The loader remeasures the common phase and strobe windows on both lanes before accepting the profile. The SD kernel and filesystem remain independent of the NAND kernel.

If the record is absent, unreadable or incompatible, the [GPL calibrator](ddr_scan.h) starts with neutral data taps. It varies the reference field and lane delays, writes and reads mixed patterns with caches off and records contiguous error-free windows. It uses the relative bit centers to adjust individual delays, then measures the common window again. Each byte lane must have at least eight consecutive passing settings. The correction slopes come from measured perturbations on one board. The command/address delay retains the original GPL default during independent measurement. The calibrator does not attempt to recreate every factory trimming step.

Both paths require hardware training, a scattered address test and mixed-data readback before loading the kernel. Failure resets DDR and attempts a fresh 480 MHz boot. Failed recovery stops before using DRAM. Measured settings last until reset, so a board without a usable record repeats calibration each time. Serial reports `DDR factory record` or `DDR auto calibration`, followed by `DDR validated 933 MHz` or `DDR fallback 480 MHz`. Each `DDR lane` line contains the lane, reference, phase, strobe and four packed delay words in hexadecimal.

Two FEL rehearsals disabled the record reader at compile time with `make -C bootloader splash-trial LAB_DDR=-DDDR_CAL SPLASH_TEST=-DDDR_FORCE_MEASURE`. Rebuild without this flag for normal use. Each independent run passed 150 two-worker and 300 four-worker checks. The DDR channel peaked at 60.7 °C and 58.3 °C respectively. All numbers below are decimal register codes, with lane 0 first.

| Profile | Reference | Phase | Strobe | 50 checks |
| --- | --- | --- | --- | --- |
| Factory record via SPI | 69 / 67 | 147 / 149 | 25 / 23 | 6.23–6.24 s |
| Independent run 1 | 63 / 64 | 148 / 147 | 25 / 24 | 6.24–6.25 s |
| Independent run 2 | 63 / 62 | 149 / 147 | 24 / 25 | 6.24 s |

These are results on one Lume. The missing-record test left the real partition intact. The factory path reproduced all four archived per-bit words per lane. Across the 32 per-bit fields the mean absolute differences from the saved settings were 4.63 and 5.78 taps respectively, with a maximum of 10. The independent runs took about 0.48 s longer in FEL than replaying the saved values without a timing sweep. Different centers can pass the same workloads. These measurements do not establish equal temperature or voltage margins.

An initial development build replayed the factory record without re-centering the lanes on three PoE cold boots. All 32 bit delays matched the archive on every boot. No DDR retry was needed. The first and third runs reached the estimated splash at 1.34 s and the link frame at 3.79 s from the first DDR banner. The second run reported a completed E907 frame, a Linux splash flag and a link frame but lacked the application's serial takeover marker, so it failed the strict splash check. A warm FEL run needed the initial 480 MHz retry.

The third cold start with unchanged factory timings produced one CRC mismatch during a four-worker run. Both input hashes still matched. A repeat on the same boot passed 600 checks and 800 byte comparisons. The cause remains open. The revised loader re-centers phase and strobe on every boot. Its FEL trial measured phase 146 / 150 and strobe 26 / 24, retained all 32 saved bit delays, and passed 450 CRC checks and 800 copy comparisons. The installed revision selected the same centers on a PoE cold start and passed another 450 CRC checks and 800 byte comparisons. CPU and DDR peaked at 63.0 and 61.8 °C respectively. From the first DDR banner, Linux entry took 1.869 s and the link frame appeared at 3.849 s. These short tests cannot rule out intermittent errors.

The separate USB `lab-fast` baseline still uses 480 MHz DDR.

Run `make -C bootloader test-ddr-cal` for synthetic timing windows, bit corrections, insufficient margins and invalid records. Use `test-lab-card` and `test-splash-sd` after building their respective images to verify the linked boot paths. UART timing summaries identify the selected DDR profile and any initial retry.

## Early LCD startup

The [splash builds](../experimental/splash/README.md) run a 32-bit E907 program during the SD or NAND read. The ARM loader asserts reset before jumping to Linux and signals a successful frame in the in-memory DTB. Linux can keep the LCD lit through the first link redraw. Only the splash builds include that firmware. The Linux backlight log records the **link frame**, even when the splash lit the panel earlier.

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

These figures cover kernel and device tree staging in FEL. They exclude Linux startup and apply to the experimental RAM helper. The original standalone image uses the conservative 480 MHz DDR profile with data caching off. The fast SD and installed NAND loaders enable temporary caching.

[Reproduce the benchmarks](#ram-caching-and-media-benchmarks) · [Read the cold-start investigation](#cold-start-investigation) · [Run the emulator](#execute-in-an-emulator)

## Permanent NAND prototype

**The Boot0 writer is a separate [bench-only operation](#boot0-installation).** Run `make -C bootloader test-selection` after building the OS. This produces three separate artifacts.

| File | Role |
| --- | --- |
| `build/bootloader/permanent.bin` | Experimental first stage that checks SD before reading the installed kernel |
| `build/EGDEV.BIN` | FAT32 root file for kernel development on a board running the free NAND loader |
| `build/ethergull-nand.bin` | Proposed logical boot volume payload, never a raw flash image |

The permanent loader reads the first MBR FAT32 partition for `EGDEV.BIN`. The EG01 header includes a route ID, DTB length, kernel length and CRC32 covering metadata and both payloads. The build tags the direct device tree with `ethergull_source=nand-sd` or `ethergull_source=nand`. A missing card, config-only card, failed read, bad checksum, invalid size or wrong image type causes the loader to try NAND. If neither is usable, the loader stops. CRC detects accidental damage. Only use trusted development media. A kernel failure after handoff requires removal of the development card and a restart.

The reader targets only the bench W25N02KV geometry. It checks the spare markers, UBI erase-counter and volume headers and their CRCs, then orders the logical blocks of dynamic volume 4 in the sys partition. An ambiguous mapping requires recovery. This is a read-only subset of UBI. The baseline `permanent.bin` accepts EG01 only. The optional `compat.bin` can instead load specifically pinned Android v2 EtherGull images from the same volume. The build extracts the layout and CRC32 of each reference, retains the existing kernel and derives the no-monitor device tree from the board tree using a generated copy recipe. No factory executable is added to the new loader. This is an integrity check for trusted media, not signature verification. The [current installed image](../docs/development-image.md#nand-installation) includes the boot label and native four-core startup. Earlier pinned kernels retain a one-CPU limit on direct boot.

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

With `--cache`, the Cortex-A7 gets temporary identity mappings for DDR and the PIO registers. The translation table is uncached and peripheral regions are execute-never Device memory. Unused sections fault. The helper invalidates caches before use, cleans and invalidates them before disabling translation, and restores the ROM control registers. Only use on the single active FEL core without DMA. The later NAND loader uses a [cacheable DDR stack](#profiling-the-installed-loader).

| DDR profile | Data cache | Write MiB/s | Read MiB/s | Copy MiB/s | Quad NAND | SD |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 480 MHz | Off | 295.74 | 21.03 | 11.84 | 6.986 s | 7.370 s |
| 480 MHz | On | 640.57 | 1010.55 | 561.15 | 1.761 s | 2.169 s |
| 933 MHz | Off | 295.74 | 29.79 | 15.89 | 5.505 s | 5.939 s |
| 933 MHz | On | 640.58 | 904.00 | 655.18 | 1.757 s | 2.027 s |

The CPU ran at 1,008 MHz. The table shows the first successful run of each combination on the same Lume with the same benchmark binary. The 933 MHz cached read rate ranged from 904.00 to 904.10 MiB/s over five runs. The corresponding copy rates ranged from 653.21 to 655.44 MiB/s. A separate USB readback of the last cached copy verified all 8 MiB after cache shutdown. Kernel decompression, Linux startup and the display are outside the measurements.

The faster DDR profile reduced uncached NAND loading by 1.48 seconds. With caching enabled it saved only 4 milliseconds in this pair of measurements. At 933 MHz the cached NAND pass spent 1.627 seconds scanning and reading, and 0.130 seconds checking and unpacking. A repeat cached load at 933 MHz took 1.758 seconds. All NAND runs matched the entire staged kernel and device tree over USB.

With the development card inserted without a reset, the 933 MHz SD run took 5.9393 s uncached and 2.0270 s cached, including setup and shutdown. Both runs selected the SD bundle and matched all 9,140,207 bytes of the staged kernel and device tree over USB. Compared with the 480 MHz profile, faster DDR saved 142 ms on the cached SD path.

### Quad SPI clock and DMA trials

The separate `spi-trial.bin` runs in RAM and returns to FEL. It leaves the installed boot paths unchanged. With the same 1,008 MHz CPU, 933 MHz DDR3 and temporary data cache, raising the SPI0 clock from 24 to 100 MHz reduced NAND staging time by **49%**.

| Configured SPI0 clock | Polling | DMA |
| ---: | ---: | ---: |
| 24 MHz | 1.7543 s | 1.5513 s |
| 48 MHz | 1.1928 s | 1.1400 s |
| 80 MHz | 0.9685 s | 0.9690 s |
| 100 MHz | 0.9009 s | 0.9200 s |

These single-board measurements include cache setup, UBI scanning, reading the pinned boot image, checking and unpacking it, and cache shutdown. USB verification follows the timer. Every configuration matched all 9,139,631 kernel and device tree bytes. The 100 MHz polling run spent 772.6 ms scanning and reading and 127.9 ms checking and unpacking. The clock values come from the programmed dividers. No external clock measurement or temperature sweep was performed.

Repeat runs at 100 MHz took 0.9009 s with polling and 0.9201 s with DMA. Both also matched the full 9,144,320-byte boot image over USB and restored the SPI and DMA clock registers.

Polling reads 64 bytes per command. DMA reads each of the 4,465 payload pages in one 2 KiB transfer through DMA0 channel 0. The descriptor and receive buffer occupy uncached memory. The CPU waits for completion and copies each page into cached RAM. Short header reads still use polling. DMA saved 203 ms at 24 MHz but took 19 ms longer at 100 MHz. Polling is the simpler candidate for further 100 MHz tests.

Build the dedicated image with the installed image as the reference. Use the prepared FEL session and shell function above with SPI0 and DMA0 idle. The trial checks the peripheral PLL, restores clock gates and compares the reconstructed boot image as well as both staged payloads over USB.

```sh
make -C bootloader test-spi-trial REFERENCE="$REFERENCE"
lume_benchmark nand --cache --spi-mhz 100
lume_benchmark nand --cache --spi-mhz 100 --dma
```

The factory boot logs reached `Starting kernel ...` at 3.378 and 3.381 seconds on the board timer. That interval includes earlier boot stages. A comparison needs a timed cold start through Linux handoff with the free loader. These FEL trials start after CPU and DDR setup and stop before the handoff.

### Experimental combined fast loader

`make -C bootloader test-fast test-psci test-panel REFERENCE="$REFERENCE"` builds a separate 64 KiB `fast.bin` candidate and a returning `fast-select.bin` rehearsal. The candidate trains DDR3 at 480 then 933 MHz, checks the CPU supply pin and steps the CPU from 480 through 720 to 1,008 MHz. It temporarily maps SRAM, DDR and peripheral registers, tries the SD override first, then uses 100 MHz quad polling for NAND. Cache maintenance finishes before the Linux jump. A failed clock guard or invalid image stops the candidate. The conservative standalone card remains unchanged.

The reset simulation exercises PLL switching and ARM handoff with mocked DDR and media results. A prepared FEL session with DDR and CPU already configured can test the shared selector separately. Use a fresh session when changing helpers.

```sh
python3 -B bootloader/install.py --device "$DEVICE" select --fast --expect sd \
    --reference "$REFERENCE" --console /dev/ttyUSB0
```

After the selector returns to FEL, remove the development card without resetting and repeat with `--expect nand`. The same board and FEL session produced these selection and staging times. USB readback matched the entire kernel and 110,935-byte DTB on all four runs.

| Source | Run 1 | Run 2 | Kernel bytes |
| --- | ---: | ---: | ---: |
| SD override | 2.0271 s | 2.0269 s | 9,029,272 |
| NAND fallback with card removed | 0.9079 s | 0.9079 s | 9,028,696 |

The combined NAND path took 7 ms longer than the 0.9009 s NAND-only polling trial. The [first installed version](../docs/development-image.md#autonomous-nand-cold-start) subsequently passed a cold boot.

#### Fast NAND handoff from FEL

The free loader started the [installed production kernel](../docs/development-image.md#nand-installation) on all four CPUs from a card-free FEL session. The first selection took 0.9078 s. USB readback matched all 9,029,936 kernel bytes and 111,119 device tree bytes. The timed launch repeated selection and checked both CRCs before entering Linux. The physical 24 MHz timer was active and CPU3 joined by kernel time 0.124775 s in the verbose run. The LCD service, distinct MAC addresses, gigabit on eth1, DHCPv4, LLDP and CDP were verified. The application displayed the route as `NAND / NAND` because the DTB describes the intended installation. For that earlier test the first stage ran from RAM. The later [autonomous cold start](../docs/development-image.md#autonomous-nand-cold-start) used the installed free loader.

| Production build 25 | FEL, loglevel 7 | FEL, loglevel 4 | USB-C cold start, factory Boot0, loglevel 4 |
| --- | ---: | ---: | ---: |
| Linux handoff | 1.040 s | 1.040 s | 3.294 s |
| LCD service | 3.716 s | 2.140 s | 4.359 s |
| Login | 3.930 s | 2.321 s | 4.523 s |
| Backlight | 5.246 s | 3.692 s | 5.908 s |
| Ethernet carrier | 8.531 s | 6.562 s | 8.799 s |

The quiet FEL run used the same kernel and changed only the loglevel digit in the device tree. Selection took 0.9079 s. Linux confirmed the 24 MHz physical timer and all four CPUs online at 0.028849 s. The serial capture through carrier shrank from 22,631 to 1,354 bytes. Backlight arrived 1.554 s earlier and carrier 1.969 s earlier in this pair of runs. Link negotiation can vary between boots.

FEL timing starts after CPU and memory setup. The factory measurement starts at the first Boot0 message. Compare the quiet runs from **Linux handoff** to isolate the later stages. Backlight took 2.652 s via FEL and 2.614 s via factory firmware. Carrier took 5.522 s and 5.505 s respectively. These single runs cannot establish a cold-start speedup.

The installed NAND and SD paths default to loglevel 4. To restore verbose NAND diagnostics, build with `make -C bootloader test-compat test-fast test-fast-boot QUIET_NAND=0 REFERENCE="$REFERENCE"`. FEL diagnostic trees retain loglevel 7. Run selection and launch without regenerating the trees in between. The quiet capture requires the verified FEL route, Linux entry, LCD service and login in order. Check `dmesg` for the physical timer and native SMP messages and `cat /sys/devices/system/cpu/online` for `0-3` after login. The verbose build checks those kernel messages automatically.

##### Procedure and earlier single-core results

Build with `make -C bootloader test-fast-boot REFERENCE="$REFERENCE"`. After a successful `select --fast --expect nand`, leave the card out. The following command ends the FEL session and starts Linux.

```sh
python3 -B bootloader/install.py --device "$DEVICE" boot-selected --fast --expect nand \
    --reference "$REFERENCE" --console /dev/ttyUSB0
```

The host verifies both staged payloads byte for byte before launch. The RAM helper repeats SD selection and NAND loading and checks the route, lengths and CRC32 values against that verified pair. It stops on a mismatch. Serial confirmation requires the FEL / NAND marker, Linux entry, the kernel command line and EtherGull login in order, without a factory restart or panic. The DTB still identifies the payload source as NAND.

| Serial milestone | Fast FEL launch | Factory restart from first Boot0 message |
| --- | ---: | ---: |
| Linux handoff marker | 1.039 s | 2.945 s |
| LCD service starting | 3.671 s | 4.012 s |
| Login prompt | 4.003 s | 4.174 s |

These are host arrival times from one run per path. FEL starts at the execute command with DDR and CPU already configured. The factory interval starts at Boot0 and includes DDR setup. The LCD marker precedes panel initialization. That earlier FEL kernel used verbose logging and one CPU. The factory run uses four CPUs and quieter logging. This comparison cannot establish a cold-start speedup. The board reported Linux 5.10.198-ethergull, the LCD process running and link on eth1.

The two interfaces reported the same MAC address on the FEL run and distinct addresses on the factory run. The driver can request the same fallback address twice. New development builds run [eg-port-macs](../firmware/overlay/usr/bin/eg-port-macs) before either port comes up. It preserves distinct addresses and derives a locally administered eth1 address from the shared one if necessary. Build 25 had distinct addresses on each port, but both changed between verbose and quiet FEL boots. Build 27 derives both from the public chip ID. The addresses matched across factory and free NAND boots.

#### Comparing serial boot milestones

Run `python3 -B bootloader/boot_time.py fast-sd --console /dev/ttyUSB0` before starting the board. Use `sd` for the conservative card, `factory` for the installed Boot0/U-Boot path and `nand` for a free first stage reading NAND directly. Add `--log build/cold-boot.log` to save the UART stream to a new file. This passive reader uses host timestamps from the first DDR or Boot0 banner. It sends no console commands. Keep the same power source and Ethernet connection for repeated runs. Measure time before the first serial banner separately if comparing wall-clock power-on times.

The JSON report distinguishes the LCD process launch, backlight after the first frame, interface initialization and first carrier. Missing events are null. A missing login, unexpected loader, second boot banner or kernel panic invalidates the run. `python3 -B bootloader/test_boot_time.py` exercises split UART messages and rejection cases.

### Profiling the installed loader

One USB-powered software restart of build 27 produced these host UART timestamps. The capture starts at the first DDR message and excludes Linux shutdown. Messages can arrive together in a USB packet. Times are approximate and include serial output.

| Event | From DDR start | Since previous event |
| --- | ---: | ---: |
| 480 MHz address test complete | 0.120 s | 0.120 s |
| 933 MHz address test complete | 0.218 s | 0.098 s |
| NAND volume mapped | 0.457 s | 0.239 s |
| Linux handoff | 3.179 s | 2.722 s |
| LCD app starts | 4.300 s | 1.122 s |
| Backlight enabled | 5.853 s | 1.552 s |

The longest pre-kernel interval covers the payload read, verification, unpacking, cache cleanup and handoff. The previous 0.908 s FEL selector measurement used a different execution location. It cannot be subtracted from the installed boot time to estimate DDR training.

The experimental `ddr-selector.bin` retains both DDR passes. After CPU setup it copies the selector into verified DDR at `0x440b0000`, checks the copy, synchronizes instruction fetch and switches to a DDR stack. This puts the CRC table and other stack data in cacheable memory during selection. The candidate explicitly enables instruction caching during the workload and restores the previous control register afterward. The new `NAND payload read` marker separates reading from verification and unpacking. The host reports the marker as null for older loaders. The candidate completed a card-free RAM boot on the Lume on 2026-12-29.

| From first DDR banner | Installed loader, warm restart | DDR selector, FEL SRAM launch |
| --- | ---: | ---: |
| Both DDR tests complete | 0.218 s | 0.222 s |
| NAND mapped | 0.457 s | 0.385 s |
| NAND payload read | — | 1.008 s |
| Linux handoff | 3.179 s | 1.145 s |
| LCD process | 4.300 s | 2.247 s |
| Backlight enabled | 5.853 s | 3.799 s |
| Ethernet carrier | 8.782 s | 6.748 s |

The two runs used the same installed NAND kernel. The FEL launch executed the reset body from SRAM with the card removed. It spent 0.624 s reading the payload after mapping and 0.136 s verifying, unpacking and handing off. Linux brought up all four cores, obtained a DHCPv4 lease and reported 1000 Mb/s full duplex on eth1. The backlight marker follows the first frame transfer. Both intervals exclude power delivery, ROM startup and loading the first stage. Each column represents one run. Autonomous cold boot of this candidate remains untested.

Build with a directory containing the installed loader’s archived `compat_data.h`, `boot.img`, `nand.dtb` and `zImage`. Use absolute paths for `PINS`. Prepare the current SD development bundle first.

```sh
PYTHONPATH="$PWD/build/bootloader-test-deps" make -C bootloader test-ddr-selector PINS="$PWD/recovery/nand-lume-BOARD/production-c2c4bf70"
```

This separate target leaves the installed NAND and standard loader build unchanged. ARM emulation tests the copy, stack switch, guard failures and handoff with simulated peripherals. A second test executes the embedded selector with the archived NAND image and current SD bundle, including corrupted inputs.

#### Persistent FEL development card

Tested on the Lume with the persistent card, PoE, VBUS-isolated USB data cable and a separate TTL console. Cycling the dedicated PoE port removed the FEL device and brought it back on the same physical USB path with a fresh address.

Use a spare standalone card for repeated RAM trials. The 64 KiB `fel-card.bin` at sector 16 consumes one-shot requests and always branches to the T153 ROM at `0x20` before DDR, UART or FAT setup. No LCD or UART output is expected while waiting in FEL. This works independently of the Linux profile in `ethergull.ini`. Power off and remove the card to restore the NAND path. The loader contains no NAND writer.

From the project root after a Linux build, with the standalone card dependencies and Unicorn installed, run

```sh
scripts/build-standalone-sd.sh --fel
sha256sum -c build/ethergull-fel-sd.img.sha256
make -C bootloader test-bench
```

Writing the whole 256 MiB image **replaces the card's partition table and data**. For an existing verified EtherGull fast card, the only required change is the loader. Back up and compare the original 128 sectors starting at sector 16 against its matching `fast-card.bin` before replacing them. Verify readback and keep the original to reverse the change. Leave the FAT32 partition and MBR intact. Use `make -C bootloader fel-card` for just the persistent stub and `make -C bootloader sd-trial` to rebuild the RAM experiment independently.

Use pyserial, sunxi-fel and a free 115200 TTL console. Set `--tool` for a local FEL binary or `--console` for a different UART. Optional `--sudo` applies only to sunxi-fel via noninteractive sudo. Start with one board and manually test a cold start. Run each launch in a fresh FEL session.

```sh
python3 -B bootloader/bench.py probe
python3 -B bootloader/bench.py sd
```

The probe reads the ROM version and reports the physical USB path. The SD trial uploads the reset code to SRAM and runs a cached selector from DDR. It reads the standalone `EGDEV.BIN` and refuses NAND fallback. The result measures DDR initialization, FAT mount to payload read and verification through kernel handoff. A one-bit retry includes recovery time and should be compared separately. The LCD reports the SD payload source. The measurement starts at the first DDR banner, excluding PoE negotiation, ROM entry and USB staging. Login is required. Carrier is optional.

For direct RAM kernel tests, rebuild the SMP manifest after changing the kernel or DTB. This uses the current EtherGull kernel and its four-core, timer and login checks. A future kernel port may need different serial markers.

```sh
make -C bootloader verify
scripts/build-smp.sh
python3 -B bootloader/bench.py kernel
```

Each attempt has its own directory under `build/bootloader/` with launch output and a UART trace once capture begins. By default the host waits up to 30 seconds for FEL and never controls power.

**Optional switch integration.** First verify the board powers down fully with PoE off and enumerates in FEL with PoE on, keeping the USB data and TTL connections in place. Use only one power source. Confirm the dedicated switch port independently and keep management reachable while it is off. Use hard cycles only on a disposable bench session with no pending writes.

Supply a trusted absolute executable with `--cycle-hook` and the physical port from `probe` with `--usb-path`. The executable receives one argument, `cycle`. It must request a timed PoE restart of that one port, return success within 30 seconds and keep credentials outside the repository. Each invocation with this hook cycles power before probing, including the first attempt. The host rejects the previous FEL address and checks the new ROM identity. The [gi17 example](../scripts/cycle-gi17) expects a local SSH alias whose remote command is limited to the dedicated port. It checks the port identity and administrative state, shuts down for five seconds and restores power even on ordinary script errors. Unlike a switch-native timed restart, this requires a working management connection for restoration. If the host or SSH connection fails, check the port manually. Link down with admin up is expected while in FEL.

After verifying the alias, physical USB path and cable on your own bench, run

```sh
python3 -B bootloader/bench.py kernel --usb-path 3-1.3 --cycle-hook "$PWD/scripts/cycle-gi17"
```

`--retries 1` or `--retries 2` enables additional cycles only after a launch times out waiting for login. Preflight failures, failed switch commands, missing enumeration, panic and rejected evidence stop the run. Leave retries disabled until the wiring, UART and recovery path have been tested.

#### One-shot FEL command

On a Lume booted with **both** the updated free loader and Linux image, connect USB-C to the host and run `eg-fel` as root on the Linux serial console. The command syncs filesystems, writes `efex` to the Linux RTC flag, checks the result and requests an orderly reboot. Check for USB ID `1f3a:efe8` on the host. Tap RESET with FEL released to leave recovery.

The next reset must select an updated loader. A standalone bootable card takes priority over NAND. Replacing only the kernel on an older loader can leave the request pending until a compatible loader starts. For the first test use the matched `build/ethergull-fast-sd.img` from `scripts/build-standalone-sd.sh --fast`. Keep that card inserted across the reboot. The bench board passed the hardware test from NAND with DEV 6BB14155. Running `eg-fel` caused USB enumeration as `1f3a:efe8`. The host used FEL to upload, verify and execute the SRAM loader. Linux reported RTC flag `0x0`, and the next normal restart booted from NAND without intervention.

The reset code checks the Lume RTC v201 registers before DDR setup. GPR6 holds the Linux flag (`0x5a`) and GPR2 holds the U-Boot request (`0x5aa5a55a`). Only matching words are cleared. A failed readback continues normal boot. A successful clear branches to the T153 ROM FEL vector at `0x20`. There is no serial prompt delay. GPR7 and unrelated requests are preserved. Use the physical FEL button if Linux cannot boot.

Run `sh tests/eg-fel.sh` to exercise the Linux command with a mock RTC. The reset tests in `test-ddr-selector` cover both request formats, a failed clear, unrelated values and a second boot after consumption. Emulation stops at ROM entry and cannot verify USB enumeration.

#### Timing the reset path over USB

Use a fresh FEL reset with the card removed. The following one-way test ends the FEL session and attempts to boot Linux from the pinned NAND image. It overwrites SRAM and initializes DDR. Keep the serial console free and set `DEVICE` to the current FEL bus:device. Use `--tool` for a local sunxi-fel executable. If USB permissions require it, `--sudo` elevates only the FEL tool.

```sh
PYTHONPATH="$PWD/build/bootloader-test-deps" make -C bootloader test-fel-reset PINS="$PWD/recovery/nand-lume-BOARD/production-c2c4bf70"
python3 -B bootloader/fel_reset.py --device "$DEVICE" --log build/fel-reset.log
```

The host checks the SoC, secondary core reset state, DDR gate and SRAM stability. It uploads at most 16 KiB starting at `0x48000` and compares the bytes over USB. After the final command the launcher disables USB0, copies the linked reset body to `0x40b00`, synchronizes the instruction cache and enters the same code as the sealed image. The ROM header and media fetch of Boot0 are outside the measurement. The serial record must include both DDR tests, the DDR selector and NAND markers, Linux entry and login. A normal NAND restart fails the candidate check. If launch stalls, release FEL and press RESET for the installed loader. Use a new log file for each run.

### Boot0 installation

The 2026-12-29 bench migration used [boot0_update.py](boot0_update.py) and its dedicated [W25N02KV helper](boot0_update.h). The writer is excluded from bootable images. It supports this Lume layout only. It is unsafe to apply this procedure to a different board or an unknown partition layout. A valid loader that hangs can require a forced FEL reset and restoration. Keep the original per-board backups and a working USB recovery connection.

* The original 1 MiB Boot0 partition contained eight identical blocks. The two fresh physical reads matched the original backup including spare bytes. The local recovery directory holds `mtd0.bin`, `boot0-pages.bin`, the before-write snapshots and the exact candidate under `production-c2c4bf70/`.
* The installed 64 KiB `fast.bin` SHA-256 was `b784a9bf3bb517d2f76516bd0ef977f6b70e518fc9b0893af1740520e7491c74`. This build included the previous build 25 Android reference as well as the current build 27 image. Each pinned Android kernel must match the corresponding size and CRC. A different build can change the first-stage hash and the accepted boot images. Use `EGDEV.BIN` for routine development.
* After `init933`, CPU clock setup and `select --fast --expect nand`, the installer checks the selected kernel and device tree, all eight blocks, physical markers, device ID, protection and on-chip ECC. Only slots 1 and 0 are writable, in that order for installation. Each update erases one 128 KiB block and programs the first 32 pages once each. The device generates ECC. Full block comparison and an independent 512-page read confirmed both writes and unchanged neighboring blocks. Slots 2–7 retained their exact factory data and spare areas.
* Build the separate helper with `make -C bootloader nand boot0-update`. Run `python3 -B bootloader/test_boot0_update.py` with Unicorn available. The installer defaults to a read-only preflight. See `python3 -B bootloader/boot0_update.py --help` for the required device, backup, candidate hash and slot. Only `--commit` allows a write. Archive the exact candidate before installation.
* For recovery, enter FEL with the card out and initialize DDR. Use the original board backup and the exact installed free candidate and digest with `--restore`. Restore slot 0 first, then 1. Run the dry check for each slot before any commit. A restore compares the programmed factory data and spare bytes against the original physical capture. Restoration has not been tested on hardware. A failed preflight requires inspecting the board state before proceeding.

#### Upgrading the installed pair

The bench upgrade uses `--upgrade-from` with the previous production directory and `--previous-sha256` with its archived `ddr-selector.bin` digest (or `fast.bin` for the older loader). The destination must match that previous loader, including the erased tail. The next allowed state is two old copies, then old in slot 0 and new in slot 1. Other pairs, incomplete writes and changed factory blocks stop the upgrade. Two independent snapshots must agree before each write.

Use a candidate directory containing the matching `ddr-selector.bin` and `ddr-media.bin`. For the SDK-free build, use 480 MHz DDR (`init`) and the normal CPU steps. Test the update helper with `python3 -B bootloader/test_boot0_update.py --upstream-nand` after building the helper and the upstream loader. The read-only `install.py` action `select --fast --upstream-nand --expect nand --reference PATH/boot.eg01 --console /dev/ttyUSB0` uses the embedded EG01 reader and the exact archived bundle already installed. It needs no Android compatibility files. For the earlier pinned loader the FEL command `select --fast --ddr-selector --expect nand --reference PATH/boot.img --console /dev/ttyUSB0` runs the embedded selector. The host verifies the selected payload against the archived running build. The installer also compares the staged selector to the copy in the candidate before allowing a write.

On this W25N02KV the observed cold power-on status bytes were `7c 19 00`. Read-only checks never change them. After validating the request and every destination byte, the FEL writer temporarily sets the volatile SR1 block protection to upper-half protection, verifies it and restores full protection before final readback. A failed register check stops the update. This is separate from the already unlocked `00 18 00` state seen after earlier factory boots. The standalone loader contains no flash writer.

#### Redundant Boot0 rehearsal

```sh
python3 -B bootloader/redundancy.py "$BACKUP_DIRECTORY" build/bootloader/fast.bin
```

The offline model checks the saved `mtd0.bin` and `boot0-pages.bin`, including physical bad-block markers. It models replacing block 1 before block 0, checking each entire block and retaining factory blocks 2 through 7. It rejects torn copies and unexpected readbacks. The Lume backup passed 128 interruption cases. This models logical data only. It does not establish BootROM search order, ECC programming, or recovery from a valid image that hangs. The separate updater verifies each block on hardware.

#### Secondary cores and panel

The [PSCI prototype](psci.c) implements the [Arm PSCI](https://documentation-service.arm.com/static/5f905b78f86e16515cdc1fca) CPU_ON and core-level AFFINITY_INFO request paths for ARM-state entry points. It uses one coherent mailbox per core. Tests simulate release, duplicate calls, startup acknowledgement and failed releases. The PSCI model does not yet have a resident monitor or exception vector. The standard kernel uses the T153 controller directly when the free loader supplies its native device tree. The factory path continues to use PSCI.

Before native SMP support, Linux reported CPUs 0–3 present with only CPU0 online and no CPU1 online control under the free loader. With factory firmware it detected PSCI 1.0 over SMC, started all four cores by kernel time 0.0244 s and successfully cycled CPU1 offline and online. CPU1 timer interrupts resumed. The following read-only observations repeated during two factory CPU1 hotplug cycles. They are status correlations, not a register programming sequence.

| Address | Factory, all online | Factory, CPU1 offline | Fresh FEL, CPU0 only |
| --- | --- | --- | --- |
| `0x09010064` | `0x40507` or `0x60507` | `0x20007` | `0x20006` |
| `0x090100c8` and `0x090100f8` | `0` | `0xff00` | `0xffffff00` |
| `0x090100fc` | `0x0ff0044d` | `0x0ff2044d` | `0x0ffe044d` |

Two snapshots after a card-free FEL reset agreed. CPU0 reported MPIDR `0x80000000` and the DDR gate read `0x00000001`. The words at `0x09010060`, `0x09010064`, `0x09010068` and `0x0901006c` read `0x40507` for CPU0 and `0x20006` for each secondary. All four words at `0x07050070` through `0x0705007c` were zero. CPU1 after Linux hotplug differs from reset in bit 0 at `0x09010064`. Do not assume that reversing the offline transition performs first startup.

Words at `0x07050074`, `0x07050078` and `0x0705007c` matched the firmware entry address `0x42900000`. The [secondary probe](secondary.S) checks MPIDR and cache state before acknowledging a fresh challenge and parking. Never execute the probe on the FEL boot CPU.

To compare those observations with a fresh FEL reset, use the separate [CPU0 snapshot](cpu_snapshot.c). It reads aligned peripheral words without initializing DDR. The host saves the 4 KiB SRAM page, reads the results and restores the page. The test emulates both helpers and checks that the snapshot writes only inside that page.

```sh
make -C bootloader test-secondary
python3 -B bootloader/install.py --device "$DEVICE" cpu-snapshot
```

#### Secondary-core release diagnostic

The [release helper](release.c) uses the per-core entry, status and request registers observed by running the board's factory backup in an offline peripheral emulator. No factory code is linked into the helper. The observed initial status for each secondary was `0xff` and the request word was `1`. The diagnostic checks those values, the core state and an unused entry slot before requesting startup. It waits for the request bit to clear and verifies a fresh challenge, MPIDR and SCTLR. The ARM tests cover refused preflight, wrong answers and timeouts.

**All three secondary cores ran the diagnostic on the Lume.** After the four 933 MHz memory sweeps passed, CPU1 initially stayed off with request `0x10001`. The shared sequencer was disabled. After verifying that the CPU1 program and challenge were intact, we set both observed timing words to 24 and enabled the sequencer. The outstanding request completed. CPU2 and CPU3 then responded on their first requests. All three returned the inverse of a separate host challenge. USB readback confirmed all three results together.

| Core | Entry address | Reported MPIDR | SCTLR | Final state word |
| --- | --- | --- | --- | --- |
| CPU1 | `0x44201000` | `0x80000001` | `0xc50878` | `0x20507` |
| CPU2 | `0x44202000` | `0x80000002` | `0xc50878` | `0x20507` |
| CPU3 | `0x44203000` | `0x80000003` | `0xc50878` | `0x20507` |

The [shared sequencer setup](power.h) now runs before the first request. The integrated ordering has passed emulation and needs a fresh hardware run.

Start from a fresh FEL reset with the card removed. The DDR test overwrites all RAM. The snapshot and DDR helper use separate SRAM pages because changing code at one address previously stalled FEL.

```sh
make -C bootloader test-release ddr933
python3 -B bootloader/install.py --device "$DEVICE" init933 --console /dev/ttyUSB0
# Continue only after successful DDR verification.
for core in 1 2 3; do
    python3 -B bootloader/install.py --device "$DEVICE" secondary --core "$core" || break
done
```

Each secondary receives a separate page at `0x44200000 + core * 4096`. Once it replies, it stays in a wait-for-interrupt loop. **Reset the board after this experiment**, including on timeout. Never reuse the pages or start Linux with the probes resident. The diagnostic does not enable SMP in Linux.

#### Native Linux SMP

The built-in [T153 CPU enable method](lume_smp.h) starts each secondary at the kernel's own physical `secondary_startup` entry. It uses the same power sequencer as the bare-metal probe. It is boot-only and provides no CPU hotplug, suspend or PSCI firmware. The compiled ARM callbacks passed emulation for the entry addresses, repeated requests and timeout. The first hardware run reached `smp: Brought up 1 node, 4 CPUs` at kernel time 0.124815 s. Linux then stalled before login. The ARM virtual timer reported secondary CPU timestamps between 2,764 and 2,899 seconds during the first second of boot. The kernel reported an RCU stall immediately after switching to the architecture counter.

The direct-boot device tree sets `arm,cpu-registers-not-fw-configured` on `/timer_arch`. This selects the physical timer on the 32-bit kernel when firmware has not synchronized the virtual counters. The host checks for a 24 MHz physical timer, a four-CPU startup and login, and rejects RCU stalls.

**The physical timer passed the FEL boot test on the Lume.** Linux 5.10.198-ethergull brought all four CPUs online at kernel time 0.124782 s. The host saw the link screen startup message at 2.703 s and login at 2.917 s after launching the preloaded image. These timings exclude DDR setup and USB upload. All four timer interrupt counts advanced under load. Both Ethernet interfaces had distinct MAC addresses and eth1 negotiated gigabit and obtained an IPv4 address.

At 1,008 MHz CPU and 933 MHz DDR3, four independent 32 MiB SHA-256 jobs completed **3.32× faster** in parallel by median elapsed time. Both cases used the same running four-core kernel. The test measures throughput including the pipe and scheduler overhead. All 24 digests matched the host and the kernel log showed no stalls after the test.

| Jobs per run | Elapsed times (s) | Median (s) |
|---|---|---|
| Four sequential | 7.14, 7.15, 7.10 | 7.14 |
| Four parallel | 2.30, 2.14, 2.15 | 2.15 |

To repeat from a fresh serial shell, subtract the first uptime field before each batch from the same field after it. Each digest should match the host command `head -c 33554432 /dev/zero | sha256sum`.

```sh
benchhash() { dd if=/dev/zero bs=65536 count=512 2>/dev/null | sha256sum; }
for mode in s p p s s p; do
    echo "$mode"
    cat /proc/uptime
    for i in 1 2 3 4; do
        if [ "$mode" = s ]; then benchhash; else benchhash & fi
    done
    wait
    cat /proc/uptime
done
```

Run `scripts/build-legacy.sh` to build one kernel for both boot paths. The build includes the CPU method in the ARM platform object without modifying the SDK. The factory `out/lume.dtb` retains PSCI over SMC. The FEL, SD, NAND and SD override trees select the native method and physical timer. When pinning older Android images, the compatibility loader limits any kernel different from the current `out/zImage` to one CPU. Rebuild the loader pins when changing kernels.

To rehearse the standard image, generate a FEL manifest and test the linked CPU callbacks and all five direct device trees.

```sh
source scripts/local-deps.sh
scripts/build-smp.sh
PYTHONPATH="$PWD/build/bootloader-test-deps" python3 -B bootloader/test_smp_linux.py
```

Use a fresh FEL reset with no card. Do not run the secondary diagnostics in this session. After a successful DDR test, the second command verifies the uploads, exits FEL and checks serial evidence for both a four-core boot and Linux login.

```sh
python3 -B bootloader/install.py --device "$DEVICE" init933 --console /dev/ttyUSB0
python3 -B bootloader/install.py --device "$DEVICE" boot-smp --console /dev/ttyUSB0
```

#### Early display

The Linux LCD service starts alongside Ethernet initialization. On the profiled restart the backlight came on 1.55 s after service launch. At the requested 1 MHz the 153,600-byte first frame alone needs at least 1.229 s on the wire. The panel sequence includes another 310 ms of explicit delays. The bootloader does not drive the panel.

The [panel scheduler](early_panel.h) models the 20, 150 and 120 ms intervals used by the Linux driver. It never waits. Only a host test uses it. Linking it into boot requires a measured SPI1 implementation that can overlap storage work without delaying kernel entry.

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

The read-only backup helper is restricted to pages 0–511 on the W25N02KV. It compares two reads of 2,048 data bytes and 128 spare bytes per page with on-chip ECC enabled. On a fresh FEL session two controller-visible captures matched byte for byte, including spare data. The data area matched the existing MTD backup and all eight copies passed the offline audit. Preserve the original backup separately. The offline planner checks the existing factory copies and models replacing only the first 128 KiB block. The separate Boot0 updater below is the only component that programs raw flash. Retained copies cannot guarantee automatic fallback if a valid first image starts but hangs.

## Standalone microSD experiment

```sh
scripts/build-standalone-sd.sh
PYTHONPATH="$PWD/build/bootloader-test-deps" make -C bootloader test-direct
```

The builder creates `build/ethergull-sd.img` locally. It places the 64 KiB eGON image at sector 16 (8 KiB) and a FAT32 partition at sector 32768. The default profile is Active. The simulation substitutes DDR training, UART and SD controller access. It executes the compiled ARM FAT32 reader, compares both payloads and checks the Linux register handoff. The bench test used a larger FAT32 partition at the same start sector with the same loader and Linux payloads. The exact 256 MiB disk image has only been tested in simulation.

For an experimental, SD-only cold-start candidate, run `scripts/build-standalone-sd.sh --fast` and then `make -C bootloader test-fast-card` with the same Python dependencies. This creates `build/ethergull-fast-sd.img` separately. Its 64 KiB loader uses the stepped CPU and DDR profiles, temporary caching and four-bit FAT reads with one-bit retry. The card contains a checksummed `EGDEV.BIN` tagged SD / SD. There is no NAND reader in this image. The simulated ARM selector checked the actual FAT payload against the expected DTB and kernel and refused injected corruption. A software restart with DEV 212A546F reached Linux handoff at 4.666 s, backlight at 7.346 s and carrier at 10.267 s from the first DDR message. Power-on timing for this version is pending.

The local log `build/sd-autonomous.log` shows DDR training, address test, direct microSD banner, SDHC selection, both file loads and Linux login in order. There was no FEL upload during restart and no factory Boot0 or U-Boot banner. The loader checks file lengths and magic values. It does not authenticate media. Use trusted cards.

For a one-way rehearsal after USB `init`, insert a staged card with `felsd.dtb` and `zImage`, then run `python3 -B bootloader/install.py --device BUS:DEVICE rehearse`. This uploads the SD reader and handoff code to DRAM. Observe UART or the display independently. The FEL disconnect alone is insufficient evidence of a successful boot. The current no-monitor tree selects native SMP. Never substitute the factory U-Boot tree `lume.dtb`.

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

Append `--prepare-linux` to the `--chain` command to stage both files over USB after the program returns. This writes and verifies a separate `build/bootloader/fel.dtb` at `0x43000000` and the manifest-checked `out/zImage` at `0x43100000`. The kernel has its initramfs built in. The current test tree selects native SMP, removes the PSCI and OP-TEE firmware interfaces and sets boot arguments without changing the normal image. The host rejects staging overlaps with device-tree reservations.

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

### PoE and FEL baseline before the kernel port

The persistent card and gi17 hook completed three full 5.10.198-ethergull RAM boots on the bench Lume. A controlled fourth attempt stopped after DDR init and deliberately withheld Linux. The retry loop cycled power and completed the next boot without intervention. This exercised recovery from a missing launch using a simulated timeout, without forcing a real kernel crash.

| Host time from FEL execute | First boot | After recovery | Repeat |
| --- | ---: | ---: | ---: |
| LCD process starts | 3.752 s | 3.804 s | 3.763 s |
| Serial login | 4.066 s | 4.116 s | 4.076 s |

All three launches confirmed four CPUs and a 24 MHz physical timer. These times exclude PoE, DDR setup and USB transfer. The first boot had 103952 KiB total and 76744 KiB available at the sample. The PoE interface eth0 negotiated 1000 Mb/s full duplex at kernel time 7.257 s and acquired IPv4. BusyBox SHA-256 over 32 MiB of zeros took 3.74 s (8.56 MiB/s) using the FEL initialization path. The 5.10 baseline zImage SHA-256 was `a0101ae4622b8affd4a6689dacd96c2eb805c3bd02d6313acf07f13fe285b67e`.

### USB-only boot backup and update rehearsal

This experimental path targets an already migrated bench Lume with two matching SDK-free GPL loaders and the W25N02KV layout. It requires a trusted local build, the exact previous EG01 image and a fresh FEL session with the card out. Do not use a factory board for the updater. From the root after building the 6.18 system, run the following read-only rehearsal with your own USB address and new backup path.

```sh
make -C bootloader nand audit
python3 -B bootloader/usb_update.py --device BUS:DEVICE \
    --previous /path/to/installed.eg01 --backup recovery/new-trial
```

The tool checks the FEL ROM, board ID continuity, NAND identity, physical Boot0 slots, loader digest, device tree, installed image and logical boot volume. It reads the boot regions twice, saves private copies with checksums and stages a one-shot Linux RAM checker. A successful check requests a fresh FEL enumeration. The host then reads back both regions again. The console is optional. The board stays in FEL with DDR initialized. Power-cycle normally to return to NAND.

For backup alone, run `install.py --device BUS:DEVICE init` followed by `install.py --device BUS:DEVICE capture --backup NEW_DIRECTORY`. For Android payloads an exact `--reference` is required. These captures cover Boot0 and the logical boot volume only. Keep a separate full factory backup. Never pass an upgraded capture to a factory restore procedure.

The separate explicit installation option permits a single-slot UBI boot update and requires a matching candidate SHA-256. It does not replace Boot0. It remains experimental. A loss of power or missing return to FEL requires inspection before further action. Software simulations of interruption cannot establish recovery on hardware.

The RC1 read-only rehearsal on the migrated Lume checked two independent captures of each boot region before and after the temporary Linux session. The device returned to FEL automatically and the board identity, Boot0 pages including spare bytes and logical boot volume all matched. No console commands were used during the USB rehearsal. The Linux SPI NAND driver clears the volatile block lock on probe. The read-only capture accepts the observed warm-return status `00 19 00`. Boot0 writes continue to reject that state. Use the updated host tools on main for this check. The original RC1 source archive predates this host-side correction.
