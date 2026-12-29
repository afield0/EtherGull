#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Audit Boot0 redundancy and a prospective single-block update offline."""
import argparse
import hashlib
from pathlib import Path
import struct

import image

PAGE, SPARE, PAGES, BLOCKS = 2048, 128, 64, 8
BLOCK = PAGE * PAGES


def audit(data, raw=None):
    if len(data) != BLOCKS * BLOCK:
        raise ValueError('expected the 1 MiB Boot0 partition')
    original = data[:image.SIZE]
    if original[4:12] != b'eGON.BT0' or struct.unpack_from('<I', original, 16)[0] != image.SIZE:
        raise ValueError('unexpected Boot0 header')
    words = list(struct.unpack('<16384I', original))
    checksum, words[3] = words[3], image.STAMP
    if sum(words) & 0xffffffff != checksum:
        raise ValueError('factory checksum mismatch')
    if data != (original + b'\xff' * (BLOCK-image.SIZE)) * BLOCKS:
        raise ValueError('expected eight identical copies with erased tails')
    if raw is None:
        return
    if len(raw) != (PAGE+SPARE)*PAGES*BLOCKS:
        raise ValueError('incomplete physical capture')
    for i in range(PAGES*BLOCKS):
        off = i * (PAGE+SPARE)
        if raw[off:off+PAGE] != data[i*PAGE:(i+1)*PAGE]:
            raise ValueError(f'physical page {i} differs from MTD backup')
        if i % PAGES < 2 and raw[off+PAGE] != 255:
            raise ValueError(f'bad block marker in page {i}')


def plan(data, candidate, raw=None):
    audit(data, raw)
    image.verify(candidate)
    if candidate[:12] != data[:12] or candidate[16:48] != data[16:48]:
        raise ValueError('incompatible public header')
    # Never emit a full-partition replacement. Model just block zero.
    proposed = candidate + b'\xff' * (BLOCK-len(candidate))
    return hashlib.sha256(proposed).hexdigest()


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mtd0', type=Path)
    cli.add_argument('--pages', type=Path)
    args = cli.parse_args()
    binary = Path(__file__).resolve().parents[1]/'build/bootloader/direct.bin'
    digest = plan(args.mtd0.read_bytes(), binary.read_bytes(),
                  args.pages.read_bytes() if args.pages else None)
    print('8 matching Boot0 copies. Physical pages:', 'checked' if args.pages else 'unchecked')
    print('Proposed block 0 SHA256', digest)
    print('Offline calculation only. Blocks 1 through 7 would remain factory copies.')
