# EtherGull first stage for the Luckfox Lume T153

**Phase 6 combines the DDR3 initializer and returning second stage in one USB FEL image. Do not flash these binaries.** The separate `stage1.bin` experiment still only prints a banner and stops. No hardware command below jumps into Linux.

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

Six image checks and eleven host transfer tests run without extra packages. Seven more tests execute linked ARM binaries using the optional Unicorn Python package.

```sh
python3 -m pip install --target build/bootloader-test-deps unicorn==2.1.4
PYTHONPATH="$PWD/build/bootloader-test-deps" make -C bootloader emulate
```

The startup test maps the 64 KiB image and mock clock, pin and UART register pages. It dirties BSS and enters in ARM System mode. It checks the supervisor stack, interrupt mask, register writes, transmitted bytes, status word and stop loop. The probe test runs at two addresses with only a 4 KiB page and UART registers mapped. It checks stack restoration, return codes, an unexpected line configuration and both transmit timeouts. Both suites passed with Buildroot GCC 15.3 and SDK GCC 10.3. The register model does not simulate clock timing or the BootROM.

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

Append `--prepare-linux` to the `--chain` command to stage both files over USB after the program returns. This writes and verifies a separate `build/bootloader/linux.dtb` at `0x43000000` and the manifest-checked `out/zImage` at `0x43100000`. The kernel has its initramfs built in. The test tree selects one CPU, removes the PSCI and OP-TEE firmware interfaces and sets boot arguments without changing the normal image. The host rejects staging overlaps with device-tree reservations.

The offline ARM entry stub sets r0 to zero, r1 to all ones and r2 to the DTB address, masks IRQ and FIQ, selects SVC mode and branches to the zImage address. The stub is excluded from the board images. A real boot still requires checking CPU and peripheral state, quiescing DMA and confirming Linux can run without the factory monitor.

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

The independent `ddr.bin` targets the Lume's single-rank 128 MiB x16 DDR3 with a 480 MHz starting profile. The factory boot log reports the final 933 MHz rate and geometry `0x30da`. Timing, pin routing and calibration settings were inferred from black-box MMIO observations of the local factory backup in an offline emulator, the board configuration and Linux clock definitions. The build does not link a factory library. The profile is board-specific and has no fast clock transition or automatic margin sweep.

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
