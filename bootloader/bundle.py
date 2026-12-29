#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Package a matched direct-boot kernel and DTB. Never access hardware."""
import struct
import zlib
from linux_handoff import ROOT, prepare, validate

for route, source, name in [(1, "nand-sd", "EGDEV.BIN"), (2, "nand", "ethergull-nand.bin")]:
    (_, tree), (_, kernel) = prepare(source)
    validate(kernel, tree)
    body = struct.pack("<III", route, len(tree), len(kernel)) + tree + kernel
    data = b"EG01" + struct.pack("<I", zlib.crc32(body)) + body
    if len(data) > 80*126976:
        raise ValueError("image exceeds bench UBI boot volume")
    (ROOT / "build" / name).write_bytes(data)
    print(name, len(data), source)
