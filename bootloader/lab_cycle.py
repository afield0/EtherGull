#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verify a standalone SD or NAND boot, optionally cycling one dedicated port."""
import argparse
import json
from pathlib import Path
import subprocess
import time
import sys

from boot_time import Capture
from fel_reset import report, splash_result
import lab_boot


def capture(route='fast-sd'):
    cap = Capture(route)
    del cap.markers['lcd_process'], cap.markers['interfaces']
    cap.markers.update(login=lab_boot.READY, io=lab_boot.IO[0])
    return cap


def main():
    import serial
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--console', default='/dev/ttyUSB0')
    cli.add_argument('--log', type=Path, required=True)
    cli.add_argument('--cycle-hook', type=Path)
    routes = cli.add_mutually_exclusive_group()
    routes.add_argument('--nand-lab', action='store_true', help='expect direct 6.18 NAND boot')
    routes.add_argument('--nand', action='store_true', help='expect direct 5.10 NAND boot')
    cli.add_argument('--splash', choices=['frame','fallback'])
    args = cli.parse_args()
    cap = Capture('nand') if args.nand else capture('nand' if args.nand_lab else 'fast-sd')
    if args.splash:
        cap.markers['rv'] = b'E907 started'
    with serial.Serial(args.console, 115200, timeout=.1, exclusive=True) as port, args.log.open('xb') as log:
        if args.cycle_hook:
            subprocess.run([args.cycle_hook.resolve(),'cycle'], check=True, timeout=30, stdout=sys.stderr)
        deadline = time.monotonic()+45
        while time.monotonic()<deadline and len(cap.times)<len(cap.markers):
            data = port.read(port.in_waiting or 1)
            if data:
                cap.feed(data,time.monotonic())
                log.write(data)
                log.flush()
    if args.nand:
        if any(marker in cap.data for marker in (b'BUG:', b'Internal error:', b'SPI transfer failed')):
            raise ValueError('NAND boot fault')
    else:
        lab_boot.verify(bytes(cap.data))
    result = report(cap)
    result.update(launch='standalone NAND' if args.nand or args.nand_lab else 'standalone SD')
    if args.splash:
        result.update(splash_result(cap,args.splash))
    print(json.dumps(result))


if __name__=='__main__':
    main()
