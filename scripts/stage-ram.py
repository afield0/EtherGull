#!/usr/bin/env python3
"""Load the Lume DTB and kernel at a stopped U-Boot prompt. Never reset or flash."""
import argparse
import binascii
import hashlib
from pathlib import Path
import struct
import zlib

OUT = Path(__file__).resolve().parents[1] / "out"
DTB, KERNEL, VDEV = 0x43000000, 0x43100000, 0x43C00000
PROMPT = b"\r\n=> "


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def images():
    sums = {name: digest for digest, name in
            (line.split() for line in (OUT / "SHA256SUMS").read_text().splitlines())}
    result = []
    for name, addr, limit in (("lume.dtb", DTB, DTB + 0x40000),
                              ("zImage", KERNEL, VDEV)):
        data = (OUT / name).read_bytes()
        require(data and hashlib.sha256(data).hexdigest() == sums[name], name + " checksum")
        end = addr + ((len(data) + 1023) // 1024) * 1024
        require(end <= limit, name + " exceeds staging area")
        print(f"{name} 0x{addr:08x}..0x{end-1:08x} CRC32 {zlib.crc32(data):08x}")
        result.append((addr, data))
    return result


def command(port, text):
    port.write(text.encode() + b"\r")
    reply = port.read_until(PROMPT)
    require(reply.endswith(PROMPT), "Expected stopped U-Boot prompt")
    return reply


def send(port, addr, data):
    port.write(f"loadx {addr:x}\r".encode())
    banner = port.read_until(b"115200 bps...")
    require(b"xmodem" in banner.lower() and f"0x{addr:x}".encode() in banner,
            "Wrong XMODEM address or mode")
    require(port.read_until(b"C").endswith(b"C"), "No CRC handshake")
    for offset in range(0, len(data), 1024):
        block = data[offset:offset+1024].ljust(1024, b"\0")
        seq = (1 + offset // 1024) % 256
        packet = bytes([2, seq, 255-seq]) + block + struct.pack(">H", binascii.crc_hqx(block, 0))
        for _ in range(8):
            port.write(packet)
            reply = port.read(1)
            if reply == b"\x06":
                break
            require(reply in (b"\x15", b"C", b""), "Unexpected XMODEM response")
        else:
            port.write(b"\x18" * 3)
            raise RuntimeError("XMODEM retries exhausted")
        if offset and offset % (512*1024) == 0:
            print(f"{offset // 1024} KiB", flush=True)
    port.write(b"\x04")
    if port.read(1) == b"\x15":
        port.write(b"\x04")
    require(port.read_until(PROMPT).endswith(PROMPT), "Transfer did not finish")
    reply = command(port, f"crc32 {addr:x} {len(data):x}")
    require(f"==> {zlib.crc32(data):08x}".encode() in reply.lower(), "RAM checksum mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", help="Stopped U-Boot serial port. Omit for offline checks.")
    args = parser.parse_args()
    payloads = images()
    if not args.port:
        return
    import serial
    with serial.Serial(args.port, 115200, timeout=3, exclusive=True) as port:
        info = command(port, "bdinfo")
        require(b"0x40000000" in info and b"0x08000000" in info and
                b"0x44e18000" in info, "Recheck U-Boot RAM map")
        require(b"Luckfox Lume" in command(port, "fdt print / model"), "Check board model")
        for addr, data in payloads:
            send(port, addr, data)
    print("RAM verified. At the U-Boot prompt use:")
    print(f"fdt addr {DTB:x} 40000")
    print("setenv bootargs console=ttyAS0,115200 clk_ignore_unused rdinit=/init mem=128M cma=8M loglevel=4 ethergull_source=uboot-ram")
    print(f"bootz {KERNEL:x} - {DTB:x}")


if __name__ == "__main__":
    main()
