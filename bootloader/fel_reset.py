#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Time a Lume reset path via a one-way SRAM upload."""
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


def binary(out, sd=False):
    stem = 'ddr-card' if sd else 'ddr-selector'
    raw = (out/(stem+'.raw')).read_bytes()
    code = (out/('fel-reset-sd.bin' if sd else 'fel-reset.bin')).read_bytes()
    check(image.pack(raw)==(out/(stem+'.bin')).read_bytes(), 'stale sealed image')
    body = raw[image.ENTRY:]
    if out.name=='calibrated-nand' and not sd:
        from pack_trial import compress
        body=compress(body)
        check(len(code)<=4*SIZE-256, 'compressed FEL stack overlap')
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
    cli.add_argument('--sd', action='store_true', help='run the SD-only DDR selector')
    cli.add_argument('--calibrated', choices=('legacy','lab'), help='compressed NAND rehearsal')
    cli.add_argument('--upstream-nand', action='store_true', help='rehearse the 6.18 EG01-only loader')
    cli.add_argument('--nand-lab', action='store_true', help='rehearse the 6.18 NAND splash selector')
    cli.add_argument('--nand-splash', action='store_true', help='rehearse the NAND splash selector in SRAM')
    cli.add_argument('--splash', choices=['frame','fallback'], help='test E907 lab SD handoff')
    args = cli.parse_args()
    check(sum(map(bool,(args.upstream_nand,args.nand_lab,args.nand_splash,args.calibrated,args.sd or args.splash)))<=1,
          'choose only one boot route')
    if args.splash:
        args.sd=True
    check(re.fullmatch(r'[0-9]{1,3}:[0-9]{1,3}',args.device), 'expected USB bus:device')
    prefix = (['sudo','-n'] if args.sudo else []) + [args.tool,'-d',args.device]
    def command(*words):
        return subprocess.check_output(prefix+list(words), timeout=10)
    lab = args.splash or args.upstream_nand or args.nand_lab or args.calibrated=='lab'
    route = 'fast-sd' if args.sd else 'nand'
    if lab:
        from lab_cycle import capture
        cap = capture(route)
    else:
        cap = Capture(route)
    folder = OUT
    if args.calibrated:
        folder = OUT.parent/'calibrated-nand'
    elif args.upstream_nand:
        folder = OUT.parent/'upstream-nand'
    elif args.nand_splash or args.nand_lab:
        folder = OUT.parent/'splash-nand'
    elif args.splash:
        folder = OUT.parent/'splash'
    if folder != OUT:
        cap.markers['rv'] = b'E907 started'
    with serial.Serial(args.console,115200,timeout=.1,exclusive=True) as port, args.log.open('xb') as log:
        stage(command,binary(folder,args.sd))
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
    if 'login' not in cap.times:
        print('No login within 25 s of launch', file=sys.stderr)
        sys.exit(75)
    result = report(cap)
    if lab:
        import lab_boot
        lab_boot.verify(bytes(cap.data))
    if folder != OUT:
        expected = args.splash or ('frame' if b'E907 frame cycles ' in cap.data else 'fallback')
        result.update(splash_result(cap,expected))
    print(json.dumps(result))


def splash_result(cap, expected):
    frame = re.search(rb'E907 frame cycles ([0-9a-f]{8})',cap.data)
    fallback = b'E907 fallback ' in cap.data
    takeover = b'EtherGull splash takeover at ' in cap.data
    check(bool(frame)==takeover and fallback!=takeover and takeover==(expected=='frame'),
          'unexpected splash outcome')
    check(cap.times['start'] < cap.times['rv'] < cap.times['handoff'], 'bad E907 order')
    if not frame:
        return dict(splash='fallback')
    elapsed = int(frame[1],16)/600000000
    minimum = 0.51 if cap.route=='nand' else 0.92
    check(minimum < elapsed < cap.times['handoff']-cap.times['rv']+0.02, 'invalid frame time')
    return dict(splash='frame', estimated_backlight_s=round(
        cap.times['rv']-cap.times['start']+elapsed,4))


def report(cap):
    timings = cap.result()
    phases = cap.phase_result()
    sd = cap.route == 'fast-sd'
    media = 'sd' if sd else 'nand'
    route = (b'Checking SD\r\n', b'SD mounted', b'SD payload read', b'Selected SD') if sd else (
        b'Checking SD then NAND', b'NAND mapped', b'NAND payload read', b'Selected NAND')
    cursor = 0
    profile = b'DDR3 keep 480 MHz' if b'DDR3 keep 480 MHz' in cap.data else b'DDR3 933 MHz'
    for marker in (b'DDR3 start', profile, b'DDR selector ready',
                   *route, cap.markers['source'], cap.markers['handoff']):
        at = cap.data.find(marker,cursor)
        check(at>=0, f'missing or disordered candidate marker {marker!r}')
        cursor = at+len(marker)
    read = phases[media+'_read']
    start = phases['sd_mounted' if sd else 'nand_mapped']
    check(read is not None and read<=timings['handoff'], 'incomplete DDR or media timing')
    profile = dict(ddr_mhz=480 if b'DDR3 keep 480 MHz' in cap.data else 933,
                   ddr_retry=b'DDR retry 480 MHz' in cap.data)
    if b'DDR factory record' in cap.data or b'DDR auto calibration' in cap.data:
        fallback = b'DDR fallback 480 MHz' in cap.data
        check(fallback != (b'DDR validated 933 MHz' in cap.data), 'ambiguous DDR outcome')
        profile = dict(ddr_mhz=480 if fallback else 933,
                       ddr_calibration='fallback' if fallback else
                           'factory' if b'DDR factory record' in cap.data else 'measured',
                       ddr_retry=b'DDR retry 480 MHz' in cap.data)
    return dict(launch='FEL SRAM', media=media, **profile, sd_retry=b'SD one-bit retry' in cap.data,
                seconds_from_first_banner=timings, loader_seconds_from_first_banner=phases,
                payload_read_s=round(read-start,4),
                verify_unpack_handoff_s=round(timings['handoff']-read,4))


if __name__=='__main__':
    main()
