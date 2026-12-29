# SPDX-License-Identifier: GPL-2.0-only
"""One-way Linux launch from a successful combined FEL session."""
from pathlib import Path
import struct
import subprocess
import tempfile
import time

from linux_handoff import ROOT, check, prepare

ENTRY = 0x44001000
OUT = ROOT / "build/bootloader"


def preflight(command, read_ram, *, selected=False):
    def word(addr):
        return struct.unpack("<I", read_ram(command, addr, 4))[0]

    check(word(0x02002c0c) & 0x10001 == 0x10001, "DDR3 is not active")
    check(word(0x03120004) & 7 == 1 and word(0x03131040) & 3 == 0, "check DDR3 status")
    check(word(0x44000bfc) == 0x45470500, "run --chain --prepare-linux first")
    check(word(0x0260000c) == 3, "UART0 unavailable")
    # Require the known FEL peripheral state. Only USB0 device should be live.
    for addr in (0x02002704, 0x0200270c, 0x02002d0c, 0x02002d1c, 0x02002d2c,
                 0x0200330c, 0x0200340c, 0x0200341c, 0x0200342c):
        if selected and addr == 0x02002d0c:
            check(word(addr) & 0x30001 == 0x10001, "unexpected SD gate")
            check(not (word(0x04020018) & (1 << 31) or word(0x04020000) & (1 << 5)),
                  "SD command or DMA active")
            continue
        check(word(addr) & 0x30001 == 0, f"unexpected active peripheral at {addr:#x}")
    check(word(0x02003304) == 0x01000100, "unexpected USB0 configuration")


def reached_login(output):
    # A watchdog fallback to factory boot can also present an EtherGull login.
    marker = output.find(b"EtherGull Linux entry=43100000 dtb=43000000")
    cmdline = output.find(b"Kernel command line: earlycon=uart8250", marker)
    login = output.find(b"ethergull login:", cmdline)
    return (0 <= marker < cmdline < login and
            not any(token in output for token in (b"HELLO! BOOT0", b"U-Boot 20", b"Kernel panic")))


def boot(command, read_ram, console):
    preflight(command, read_ram)
    (dtb, tree), (kernel, image) = prepare()
    code = (OUT / "launch.bin").read_bytes()
    check(0 < len(code) <= 0xbf8 and len(code) % 4 == 0, "bad launch image")
    for pos in range(0, len(image), 1 << 20):
        data = image[pos:pos + (1 << 20)]
        check(read_ram(command, kernel + pos, len(data)) == data,
              f"staged kernel mismatch at {kernel + pos:#x}")
    print("Verified entire staged kernel", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "part.bin"
        for addr, data in ((dtb, tree), (ENTRY, code)):
            path.write_bytes(data)
            command("write", hex(addr), str(path))
            check(read_ram(command, addr, len(data)) == data, f"upload mismatch at {addr:#x}")
    print("Verified test DTB and launcher. Switching from FEL to TTL.", flush=True)
    enter(command, console)


def enter(command, console, filename="linux-serial.log"):
    console.reset_input_buffer()
    log = OUT / filename
    with log.open("wb") as capture:
        try:
            command("exe", hex(ENTRY))
        except subprocess.SubprocessError as error:
            # The last USB transaction can lose its ACK on controller reset.
            print(f"FEL disconnected during launch ({error}). Checking UART.", flush=True)
        deadline = time.monotonic() + 75
        console.timeout = 0.2
        output = bytearray()
        while time.monotonic() < deadline:
            part = console.read(console.in_waiting or 1)
            if not part:
                continue
            capture.write(part)
            capture.flush()
            output.extend(part)
            if b"ethergull login:" in output or b"Kernel panic" in output:
                tail = console.read(4096)
                capture.write(tail)
                output.extend(tail)
                break
    print(output[-800:].decode(errors="replace"))
    check(reached_login(output), f"boot unconfirmed, inspect {log}")
