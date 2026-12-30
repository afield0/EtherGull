#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline two-copy Boot0 migration rehearsal. No flash or output image."""
import argparse
from pathlib import Path
import image
from nand_plan import plan, BLOCK, PAGE, BLOCKS

ORDER = (1, 0)
ERASED = b'\xff' * BLOCK


def next_block(current, factory, target, previous=None):
    """Classify complete block readbacks. Stop on any unknown or torn copy."""
    if len(current) != BLOCKS or current[2:] != [factory]*6:
        raise ValueError('factory recovery copies changed')
    old = factory if previous is None else previous
    if old == target:
        raise ValueError('identical Boot0 images')
    if current[:2] == [old, old]:
        return 1
    if current[:2] == [old, target]:
        return 0
    if current[:2] == [target, target]:
        return None
    raise ValueError('unexpected Boot0 state, require independent recovery')


def rehearse(backup, raw, candidate):
    if not raw:
        raise ValueError('physical pages required')
    digest = plan(backup, candidate, raw)
    factory = backup[:BLOCK]
    target = candidate + ERASED[len(candidate):]
    if factory == target:
        raise ValueError('identical target')
    current = [backup[i:i+BLOCK] for i in range(0, len(backup), BLOCK)]
    cuts = 0
    for slot in ORDER:
        if next_block(current, factory, target) != slot:
            raise ValueError('unexpected next slot')
        current[slot] = ERASED
        for pos in range(0, image.SIZE, PAGE):
            # Model losing power after erase, between pages and mid-page.
            for end in (pos, pos + PAGE//2):
                current[slot] = target[:end] + ERASED[end:]
                if current[slot] == target:
                    continue
                if current.count(factory) < 6:
                    raise ValueError('recovery invariant failed')
                try:
                    next_block(current, factory, target)
                except ValueError:
                    cuts += 1
                else:
                    raise ValueError('accepted incomplete programming')
            current[slot] = target[:pos+PAGE] + ERASED[pos+PAGE:]
        image.verify(current[slot][:image.SIZE])
        if current[slot] != target:
            raise ValueError('block readback failed')
    if next_block(current, factory, target) is not None:
        raise ValueError('incomplete migration')
    return digest, cuts


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('backup', type=Path)
    cli.add_argument('candidate', type=Path)
    args = cli.parse_args()
    digest, cuts = rehearse((args.backup/'mtd0.bin').read_bytes(),
                            (args.backup/'boot0-pages.bin').read_bytes(),
                            args.candidate.read_bytes())
    print(f'Simulation only. Blocks 1 then 0, six factory copies retained. {cuts} interruptions refused.')
    print('Candidate block SHA256', digest)
