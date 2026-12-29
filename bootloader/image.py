#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Package the EtherGull SRAM experiment. No device or flash operations."""
import argparse
from pathlib import Path
import struct

SIZE = 65536
ENTRY = 0xB00
STAMP = 0x5F0A6C39
CHECK = 12


def layout(data):
    if not ENTRY + 4 <= len(data) <= SIZE:
        raise ValueError("image size outside SRAM limits")
    branch, magic, check, size, public, version, ret, run, cpu, platform = (
        struct.unpack_from("<I8s7I8s", data)
    )
    if magic != b"eGON.BT0" or size != SIZE or public != 48:
        raise ValueError("bad NAND header")
    if (version, ret, run, cpu, platform) != (0, 0x40000, 0x40000, 0, bytes(4) + b"4.0\0"):
        raise ValueError("unexpected Lume header fields")
    # An unconditional ARM B, with a signed 24-bit displacement relative to PC+8.
    displacement = ((branch & 0xffffff) ^ 0x800000) - 0x800000
    if branch >> 24 != 0xea or 8 + displacement * 4 != ENTRY:
        raise ValueError("branch does not land on reset")
    if any(data[public:ENTRY]):
        raise ValueError("unexpected private header data")
    if data[ENTRY:ENTRY+4] in (bytes(4), b"\xff" * 4):
        raise ValueError("empty reset instruction")
    return check


def verify(data):
    stored = layout(data)
    if len(data) != SIZE:
        raise ValueError("image must be exactly 64 KiB")
    total = sum(word for word, in struct.iter_unpack("<I", data))
    if ((total - stored + STAMP) & 0xffffffff) != stored:
        raise ValueError("checksum mismatch")


def pack(raw):
    if layout(raw) != STAMP:
        raise ValueError("expected an unsealed linker image")
    data = bytearray(raw.ljust(SIZE, b"\0"))
    checksum = sum(struct.unpack(f"<{SIZE // 4}I", data)) & 0xffffffff
    struct.pack_into("<I", data, CHECK, checksum)
    verify(data)
    return bytes(data)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    build = sub.add_parser("pack")
    build.add_argument("raw", type=Path)
    build.add_argument("image", type=Path)
    sub.add_parser("verify").add_argument("image", type=Path)
    args = cli.parse_args()
    try:
        if args.action == "pack":
            args.image.write_bytes(pack(args.raw.read_bytes()))
        else:
            verify(args.image.read_bytes())
            print(f"{args.image}: verified SRAM experiment, reset at 0x40b00")
    except (ValueError, OSError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
