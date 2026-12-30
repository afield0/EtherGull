#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verify a standalone 6.18 SD boot, optionally cycling one dedicated port."""
import argparse
import json
from pathlib import Path
import subprocess
import time

from boot_time import Capture
from fel_reset import report
import lab_boot


def capture():
    cap = Capture('fast-sd')
    del cap.markers['lcd_process'], cap.markers['interfaces']
    cap.markers.update(login=lab_boot.READY, io=lab_boot.IO[0])
    return cap


def main():
    import serial
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--console', default='/dev/ttyUSB0')
    cli.add_argument('--log', type=Path, required=True)
    cli.add_argument('--cycle-hook', type=Path)
    args = cli.parse_args()
    cap = capture()
    with serial.Serial(args.console, 115200, timeout=.1, exclusive=True) as port, args.log.open('xb') as log:
        if args.cycle_hook:
            subprocess.run([args.cycle_hook.resolve(),'cycle'], check=True, timeout=30)
        deadline = time.monotonic()+45
        while time.monotonic()<deadline and len(cap.times)<len(cap.markers):
            data = port.read(port.in_waiting or 1)
            if data:
                cap.feed(data,time.monotonic())
                log.write(data)
                log.flush()
    lab_boot.verify(bytes(cap.data))
    result = report(cap)
    result.update(launch='standalone SD')
    print(json.dumps(result))


if __name__=='__main__':
    main()
