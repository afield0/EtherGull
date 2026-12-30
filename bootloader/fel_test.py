#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run fixed-address Lume RAM tests through USB FEL."""
import argparse
import hashlib
from pathlib import Path
import re
import secrets
import struct
import subprocess
import tempfile

BASE = 0x48000
DRAM = 0x44000000
SIZE = 4096
SUCCESS = 0x45470200
BANNER = b"EtherGull stage1 UART0 OK\r\n"


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def read_ram(command, addr, size):
    # Some sunxi-fel versions prefix stdout dumps with SoC warnings.
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / "readback.bin"
        binary.touch()
        command("read", hex(addr), hex(size), str(binary))
        result = binary.read_bytes()
    check(len(result) == size, f"short FEL read at {addr:#x}")
    return result


def require_park_free(command, core=None):
    """Never overwrite a live secondary's page or hand its DDR to Linux."""
    entries = struct.unpack('<3I', read_ram(command, 0x07050074, 12))
    states = struct.unpack('<3I', read_ram(command, 0x07051054, 12))
    for index, (vector, state) in enumerate(zip(entries, states), 1):
        if core is None or index >= core:
            check(vector == 0 and state == 255, f'CPU{index} not in reset, reset into FEL')
        else:
            check(vector == 0x44200000+4096*index, 'run secondary cores in order after reset')
            box = read_ram(command, vector+0xfc0, 24)
            nonce, mpidr, control, reply, done, target = struct.unpack('<6I', box)
            check(nonce and mpidr & 0xffffff == index and not control & 5 and
                  reply == (nonce ^ 0xffffffff) and done == 0x45470101 and target == index,
                  f'CPU{index} did not confirm startup, reset into FEL')


def run(command, console, code, ddr=False, block=None, stage2=False, payload=None, sweep933=False):
    if sweep933:
        check(payload and len(code)<=0x1bf4, "933 MHz sweep requires the SRAM chain")
    memtest = block is not None
    chain = payload is not None
    size = 8192 if ddr or chain else SIZE
    offset = size - 1028
    expected = 0x45470400 if ddr else SUCCESS
    banner = b"DDR3 address test OK\r\n" if ddr else BANNER
    if memtest:
        check(not ddr, "run initialization first")
        check(0 <= block < 32 and len(code) <= offset - 4, "invalid memory block or code")
        expected = 0x45470411
        banner = b"DDR3 block OK\r\n"
    check(0 < len(code) <= offset and len(code) % 4 == 0, "invalid FEL test size")
    base = DRAM if stage2 else BASE
    address = hex(base)
    if chain:
        check(not (ddr or memtest or stage2), "chain must run alone")
        check(payload and code.endswith(payload) and len(code) <= offset - 4, "wrong embedded stage2")
        gate = int.from_bytes(read_ram(command, 0x02002c0c, 4), "little")
        check(gate & 0x10001 == 1, "chain requires a fresh FEL reset")
        nonce = secrets.randbits(32)
        expected = 0x45470600
        banner = (f"SRAM calling DRAM\r\nEtherGull stage2 DRAM entry=44000000 sp=44000ff8 "
                  f"nonce={nonce:08x}\r\nDRAM returned to SRAM\r\n").encode()
    if stage2:
        check(not ddr and not memtest and len(code) <= offset - 4, "invalid stage2 image")
        nonce = secrets.randbits(32)
        expected = 0x45470500
        banner = f"EtherGull stage2 DRAM entry=44000000 sp=44000ff8 nonce={nonce:08x}\r\n".encode()
        for addr, mask, value in ((0x02002c0c, 0x10001, 0x10001), (0x03120004, 7, 1),
                                  (0x03131040, 3, 0), (0x0260000c, 0xff, 3)):
            word = int.from_bytes(read_ram(command, addr, 4), "little")
            check(word & mask == value, f"stage2 prerequisite failed at {addr:#x}")

    def page():
        return b"".join(read_ram(command, a, SIZE) for a in range(base, base + size, SIZE))

    def write(data):
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "page.bin"
            for pos in range(0, size, SIZE):
                binary.write_bytes(data[pos:pos+SIZE])
                command("write", hex(base + pos), str(binary))

    original = page()
    if stage2:
        swept = hashlib.shake_128(struct.pack("<I", base)).digest(SIZE)
        sparse = struct.pack("<I", base ^ 0x55aa55aa)
        if original != swept:
            check(original[:4] == sparse, "expected Phase 4 test data at stage2 address")
            verify_ddr(command)
    check(page() == original, "RAM is changing, check the ROM memory map")
    # Poison the result so a previous success can never pass this run.
    staged = bytearray(original)
    staged[:len(code)] = code
    if sweep933:
        struct.pack_into("<I", staged, offset-8, 0)
    if stage2 or chain:
        struct.pack_into("<I", staged, offset - 4, nonce)
    if memtest:
        struct.pack_into("<I", staged, offset - 4, block)
    struct.pack_into("<I", staged, offset, 0xa5a5a5a5)
    print(f"Staging {len(code)} bytes at {address}", flush=True)
    write(staged)
    if page() != staged:
        write(original)
        check(page() == original, "RAM restore failed, reset the board")
        raise RuntimeError("upload mismatch, execution cancelled")
    if console is None:
        check(chain, "USB-only operation requires the nonce-checked chain")
    else:
        console.reset_input_buffer()
    try:
        print("RAM upload verified, executing", flush=True)
        command("exe", address)
        if sweep933:
            mailbox = base + offset
            for step in range(1,129):
                status, = struct.unpack("<I", read_ram(command, mailbox, 4))
                check(status == (0x45470422 if step==1 else 0x45470421),
                      f"933 MHz training or sweep failed before step {step}: {status:#x}")
                if step==1 or (step-1)%32==0:
                    print(f"DDR933 sweep {step//32+1}/4", flush=True)
                struct.pack_into("<III", staged, offset-8, step, nonce, 0xa5a5a5a5)
                with tempfile.TemporaryDirectory() as work:
                    req = Path(work)/"request.bin"
                    req.write_bytes(staged[offset-8:offset+4])
                    command("write",hex(mailbox-8),str(req))
                check(read_ram(command, mailbox-8, 12)==staged[offset-8:offset+4],
                      "DDR sweep request mismatch")
                command("exe", address)
        if console is None:
            output = b""
        elif memtest:
            output = b""
            try:
                console.timeout = 120
                for _ in range(5):
                    line = console.readline()
                    print("UART", line, flush=True)
                    output += line
                    if line not in (b"fill\r\n", b"check\r\n"):
                        break
            finally:
                console.timeout = 2
        else:
            output = console.read_until(banner)
            print("UART", output, flush=True)
        after = page()
    except RuntimeError:
        if sweep933:
            write(original)
            check(page()==original, "SRAM restore failed, reset into FEL")
        raise
    except subprocess.SubprocessError:
        if console is not None:
            print("Last UART output", console.read(128))
        raise
    write(original)
    check(page() == original, "RAM restore failed, reset the board")
    status, = struct.unpack_from("<I", after, offset)
    report = f"FEL returned, RAM restored, stage_status={status:#010x}, UART={output!r}"
    check(after[:offset] == staged[:offset], "unexpected code or padding change")
    check(status == expected and (console is None or output.endswith(banner)), "FEL test failed. " + report)
    if chain:
        result = read_ram(command, DRAM, SIZE)
        check(result[:len(payload)] == payload, "DRAM code mismatch")
        check(struct.unpack_from("<II", result, 0xbf8) == (nonce, 0x45470500),
              "wrong stage2 nonce or result")
    return report


def verify_ddr(command):
    """Check the probe's last pass from the USB host, including the last word."""
    addresses = [0x40000000, 0x47fffffc] + [0x40000000 + (1 << i) for i in range(2, 27)]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "word.bin"
        for address in addresses:
            path.write_bytes(b"")
            command("read", hex(address), "4", str(path))
            check(path.read_bytes() == struct.pack("<I", address ^ 0x55aa55aa),
                  f"DDR readback failed at {address:#x}")
    print("USB verified all 27 DDR3 test words")


def usb_sweep(command):
    """Fill all DDR before checking any block so aliasing cannot hide."""
    length = 1 << 20
    base = 0x40000000
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "ddr.bin"
        for action in ("write", "read"):
            for block in range(128):
                addr = base + length * block
                data = hashlib.shake_128(struct.pack("<I", addr)).digest(length)
                if action == "write":
                    path.write_bytes(data)
                    command("write", hex(addr), str(path))
                else:
                    path.write_bytes(b"")
                    command("read", hex(addr), hex(length), str(path))
                    actual = path.read_bytes()
                    check(len(actual) == length, f"short read at {addr:#x}")
                    if actual != data:
                        pos = next(i for i in range(length) if data[i] != actual[i])
                        raise RuntimeError(f"DDR mismatch at {addr+pos:#x}: "
                                           f"expected {data[pos]:02x}, got {actual[pos]:02x}")
                if not block or (block + 1) % 8 == 0:
                    print(f"USB {action} {block + 1}/128 MiB", flush=True)
    print("USB verified all 134217728 bytes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--boot-linux", action="store_true",
                      help="leave FEL and start Linux from verified Phase 6 RAM contents")
    mode.add_argument("--chain", action="store_true", help="initialize DDR and call embedded stage2 on fresh FEL reset")
    mode.add_argument("--stage2", action="store_true", help="run the returning DRAM probe after --ddr or --usb-sweep")
    mode.add_argument("--usb-sweep", action="store_true", help="overwrite and verify all DDR via FEL after --ddr")
    mode.add_argument("--memtest", action="store_true", help="overwrite all 128 MiB immediately after --ddr")
    mode.add_argument("--ddr", action="store_true", help="initialize and test DDR3 on a freshly reset Lume")
    parser.add_argument("--prepare-linux", action="store_true",
                        help="after --chain, stage and verify the kernel and test DTB without booting")
    parser.add_argument("--tool", default="sunxi-fel")
    parser.add_argument("--sudo", action="store_true", help="run only sunxi-fel via sudo -n")
    parser.add_argument("--device", required=True, help="USB bus:device from lsusb")
    parser.add_argument("--soc", required=True, help="expected hexadecimal FEL SoC ID")
    parser.add_argument("--port", required=True, help="115200 TTL serial port")
    args = parser.parse_args()
    if args.prepare_linux and not args.chain:
        parser.error("--prepare-linux requires --chain")
    if not re.fullmatch(r"[0-9]{1,3}:[0-9]{1,3}", args.device):
        parser.error("expected bus:device")
    if not re.fullmatch(r"[0-9a-fA-F]{4,8}", args.soc):
        parser.error("expected hexadecimal SoC ID")

    def command(*words):
        prefix = ["sudo", "-n"] if args.sudo else []
        return subprocess.check_output([*prefix, args.tool, "-d", args.device, *words], timeout=12)

    version = command("version")
    print(version.decode(errors="replace").strip())
    match = re.search(rb"AWUSBFEX soc=([0-9a-fA-F]+)", version)
    check(match and int(match[1], 16) == int(args.soc, 16), "unexpected FEL device")
    if args.ddr or args.memtest or args.usb_sweep or args.stage2 or args.chain or args.boot_linux:
        check(int(match[1], 16) == 0x1922 and b"scratchpad=00068000" in version,
              "unexpected Lume ROM")
        require_park_free(command)
    if args.usb_sweep:
        verify_ddr(command)
        usb_sweep(command)
        return
    import serial
    name = "memtest.bin" if args.memtest else "ddr.bin" if args.ddr else "fel.bin"
    if args.stage2:
        name = "stage2.bin"
    if args.chain:
        name = "chain.bin"
    binary = Path(__file__).resolve().parents[1] / "build/bootloader" / name
    with serial.Serial(args.port, 115200, timeout=2, exclusive=True) as port:
        if args.boot_linux:
            from launch import boot
            boot(command, read_ram, port)
            return
        code = binary.read_bytes()
        if args.memtest:
            verify_ddr(command)
            for block in range(32):
                print(f"Testing block {block} at {0x40000000 + (block << 22):#x}", flush=True)
                print(run(command, port, code, block=block))
            print("Verified 128 MiB in 32 blocks")
            return
        payload = binary.with_name("stage2.bin").read_bytes() if args.chain else None
        print(run(command, port, code, args.ddr, stage2=args.stage2, payload=payload))
        if args.ddr:
            verify_ddr(command)
        if args.prepare_linux:
            from linux_handoff import stage_linux
            stage_linux(command, read_ram)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc)) from exc
