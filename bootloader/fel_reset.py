#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Time a card-free Lume reset path via a one-way SRAM upload."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import time

from boot_time import Capture
from fel_test import BASE, SIZE, check, read_ram, require_park_free
from install import OUT, upload
import image


def binary(out):
    raw = (out/'ddr-selector.raw').read_bytes()
    code = (out/'fel-reset.bin').read_bytes()
    check(image.pack(raw)==(out/'ddr-selector.bin').read_bytes(), 'stale sealed image')
    body = raw[image.ENTRY:]
    check(0<len(code)<=4*SIZE and len(code)%4==0 and
          code.endswith(body+bytes(-len(body)%4)), 'unexpected reset payload')
    return code


def stage(command, code):
    version = command('version')
    check(re.search(rb'AWUSBFEX soc=0*1922\b', version) and b'scratchpad=00068000' in version,
          'unexpected FEL ROM')
    require_park_free(command)
    gate = int.from_bytes(read_ram(command, 0x02002c0c, 4), 'little')
    check(gate & 0x10001 == 1, 'fresh FEL reset required')
    def snapshot():
        return b''.join(read_ram(command,BASE+i,min(SIZE,len(code)-i))
                        for i in range(0,len(code),SIZE))
    check(snapshot()==snapshot(), 'SRAM changed during preflight')
    for i in range(0,len(code),SIZE):
        upload(command,BASE+i,code[i:i+SIZE])
    check(snapshot()==code, 'SRAM changed after upload')


def main():
    import serial
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--device', required=True)
    cli.add_argument('--console', default='/dev/ttyUSB0')
    cli.add_argument('--tool', default='sunxi-fel')
    cli.add_argument('--sudo', action='store_true', help='run only sunxi-fel via sudo -n')
    cli.add_argument('--log', type=Path, required=True)
    args = cli.parse_args()
    check(re.fullmatch(r'[0-9]{1,3}:[0-9]{1,3}',args.device), 'expected USB bus:device')
    prefix = (['sudo','-n'] if args.sudo else []) + [args.tool,'-d',args.device]
    def command(*words):
        return subprocess.check_output(prefix+list(words), timeout=10)
    cap = Capture('nand')
    with serial.Serial(args.console,115200,timeout=.1,exclusive=True) as port, args.log.open('xb') as log:
        stage(command,binary(OUT))
        port.reset_input_buffer()
        # Keep recording while the USB tool waits for its final ACK.
        proc = subprocess.Popen(prefix+['exe',hex(BASE)], stdout=sys.stderr)
        try:
            deadline = time.monotonic()+25
            while time.monotonic()<deadline and len(cap.times)<len(cap.markers):
                data = port.read(port.in_waiting or 1)
                if data:
                    now = time.monotonic()
                    log.write(data)
                    log.flush()
                    cap.feed(data,now)
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=3)
    print(json.dumps(report(cap)))


def report(cap):
    timings = cap.result()
    phases = cap.phase_result()
    cursor = 0
    for marker in (b'DDR3 start',b'DDR3 933 MHz',b'DDR selector ready',
                   b'Checking SD then NAND',b'NAND mapped',b'NAND payload read',
                   b'Selected NAND',b'NAND / NAND',cap.markers['handoff']):
        at = cap.data.find(marker,cursor)
        check(at>=0, f'missing or disordered candidate marker {marker!r}')
        cursor = at+len(marker)
    check(phases['nand_read'] is not None and phases['nand_read']<=timings['handoff'],
          'incomplete DDR or NAND timing')
    return dict(launch='FEL SRAM',seconds_from_first_banner=timings,
                loader_seconds_from_first_banner=phases,
                payload_read_s=round(phases['nand_read']-phases['nand_mapped'],4),
                verify_unpack_handoff_s=round(timings['handoff']-phases['nand_read'],4))


if __name__=='__main__':
    main()
