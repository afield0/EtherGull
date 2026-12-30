#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Repeat card-free PoE boots using the bench's dedicated Gi17 hook."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

import serial
from check import command

root = Path(__file__).resolve().parents[2]
cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('directory', type=Path)
cli.add_argument('--count', type=int, default=50)
cli.add_argument('--serial', default='/dev/ttyUSB0')
args = cli.parse_args()
if not 1 <= args.count <= 50:
    cli.error('expected 1 to 50 boots')


def identity():
    with serial.Serial(args.serial, 115200, timeout=4, exclusive=True) as port:
        command(port, '')
        lines = command(port, 'test ! -b /dev/mmcblk0 && head -1 /run/ethergull.log; cat /run/eg-profile')
        if len(lines) != 2 or not lines[0].endswith('bootloader / kernel: NAND / NAND') or lines[1] != 'active yes yes - - - DEFAULT yes yes yes':
            raise RuntimeError(f'Expected default card-free NAND system: {lines}')
        return lines[0]


args.directory.mkdir(parents=True, exist_ok=False)
expected = identity()
print(expected, flush=True)
for i in range(1, args.count+1):
    log = args.directory/f'{i:02}.log'
    result = subprocess.check_output([
        sys.executable, '-B', root/'bootloader/lab_cycle.py', '--nand-lab',
        '--splash', 'frame', '--console', args.serial, '--cycle-hook',
        root/'scripts/cycle-gi17', '--log', log])
    record = json.loads(result)
    time.sleep(1)
    record['firmware'] = identity()
    log.with_suffix('.json').write_bytes(json.dumps(record).encode()+b'\n')
    if record['firmware'] != expected or record['ddr_retry'] or record['sd_retry']:
        raise RuntimeError(f'Unexpected firmware or retries on boot {i}')
    print('PASS', i, record['seconds_from_first_banner'], flush=True)
