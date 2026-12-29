#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""USB-only T153 installation helpers. Select the exact FEL bus and device."""
import argparse
import hashlib
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import time

from fel_test import check, run, read_ram

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build/bootloader'
ENTRY = 0x44001000


def upload(command, addr, data):
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / 'upload.bin'
        p.write_bytes(data)
        command('write', hex(addr), str(p))
        check(read_ram(command, addr, len(data)) == data, 'USB upload mismatch')


def audit(command, reference, backup):
    check(reference and reference.is_file(), 'audit needs --reference boot.img')
    expected = reference.read_bytes()
    leb = 126976
    check(expected.startswith(b'ANDROID!') and len(expected) <= 80*leb,
          'expected installed Android boot image')
    check(not backup or not backup.exists(), 'backup must be a new file')
    entry = 0x44030000
    code = (OUT / 'audit.bin').read_bytes()
    check(0 < len(code) < 0x3000, 'invalid audit binary')
    upload(command, entry, code)

    def invoke(request):
        upload(command, entry+0x3bf8, struct.pack('<II', request, 0))
        command('exe', hex(entry))
        status = read_ram(command, entry+0x3bfc, 4)
        check(status == struct.pack('<I', 0x45470a00),
              f'audit failed at request {request}, status {status.hex()}')

    for first in range(57, 2048, 64):
        invoke(first)
        if (first-57)%512 == 0:
            print(f'Scanning UBI blocks from {first}', flush=True)
    mapping = struct.unpack('<80H', read_ram(command, 0x44020000, 160))
    count = (len(expected)+leb-1)//leb
    print(f'Boot volume: {sum(bool(x) for x in mapping)} mapped blocks, need {count}', flush=True)
    check(all(57 <= x < 2048 for x in mapping[:count]) and len(set(mapping[:count])) == count,
          'incomplete or duplicate boot map')
    captured = bytearray()
    for index in range(count):
        invoke(2048+index)
        start = index*leb
        piece = expected[start:start+leb]
        data = read_ram(command, 0x44100000, len(piece))
        check(data == piece, f'boot payload mismatch at LEB {index}, PEB {mapping[index]}')
        captured.extend(data)
        if not index%8:
            print(f'Checked {index+1}/{count} logical blocks', flush=True)
    if backup:
        with backup.open('xb') as f:
            f.write(captured)
        backup.chmod(0o600)
    print('Installed boot image verified', len(captured), hashlib.sha256(captured).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device', required=True)
    parser.add_argument('--tool', default='sunxi-fel')
    parser.add_argument('--sudo', action='store_true')
    parser.add_argument('action', choices=['init', 'init933', 'identify', 'backup', 'rehearse', 'audit', 'select', 'boot-selected', 'nand-bench', 'cpu-clock', 'performance'])
    parser.add_argument('--backup', type=Path)
    parser.add_argument('--expect', choices=['sd','nand'], help='fail if selection differs')
    parser.add_argument('--console', help='optional read-only console for selection timing')
    parser.add_argument('--reference', type=Path, help='known installed boot.img to compare')
    parser.add_argument('--workload', choices=['ram','nand','sd'])
    parser.add_argument('--cache', action='store_true')
    parser.add_argument('--mhz', type=int, choices=[480,720,1008])
    args = parser.parse_args()
    if (args.action == 'cpu-clock') != (args.mhz is not None):
        parser.error('cpu-clock and --mhz must be used together')
    if args.expect and args.action not in ('select', 'boot-selected'):
        parser.error('--expect requires select or boot-selected')
    if args.action == 'boot-selected' and (args.expect != 'sd' or not args.console):
        parser.error('boot-selected requires --expect sd and --console')
    check(re.fullmatch(r'[0-9]{1,3}:[0-9]{1,3}', args.device), 'expected USB bus:device')

    def command(*words):
        prefix = ['sudo', '-n'] if args.sudo else []
        return subprocess.check_output([*prefix, args.tool, '-d', args.device, *words], timeout=15)

    version = command('version')
    print(version.decode().strip(), flush=True)
    check(re.search(rb'AWUSBFEX soc=0*1922\b', version) and b'scratchpad=00068000' in version,
          'unexpected FEL ROM')
    if args.action == 'init933':
        import serial
        check(args.console, 'init933 requires --console')
        with serial.Serial(args.console, 115200, timeout=2, exclusive=True) as port:
            try:
                print(run(command, port, (OUT/'chain933.bin').read_bytes(),
                          payload=(OUT/'stage2.bin').read_bytes(), sweep933=True))
            finally:
                if port.in_waiting:
                    print(port.read(port.in_waiting).decode(errors='replace'))
        return
    if args.action == 'init':
        print(run(command, None, (OUT / 'chain.bin').read_bytes(),
                  payload=(OUT / 'stage2.bin').read_bytes()))
        return
    for addr, mask, expected in [(0x02002c0c, 0x10001, 0x10001), (0x03120004, 7, 1),
                                 (0x44000bfc, 0xffffffff, 0x45470500)]:
        check(int.from_bytes(read_ram(command, addr, 4), 'little') & mask == expected,
              'run init in a fresh FEL session first')
    if args.action == 'performance':
        from performance import measure
        measure(command, read_ram, upload, ROOT, OUT, args, check)
        return
    if args.action == 'cpu-clock':
        entry = 0x44030000
        code = (OUT/'cpu-clock.bin').read_bytes()
        check(0 < len(code) <= 0x3bd0, 'invalid clock helper')
        upload(command, entry, code)
        upload(command, entry+0x3bf8, struct.pack('<II', args.mhz, 0))
        command('exe', hex(entry))
        status, = struct.unpack('<I', read_ram(command, entry+0x3bfc, 4))
        print('Clock preflight:', *(hex(x) for x in struct.unpack(
            '<7I', read_ram(command, entry+0x3bd0, 28))))
        pll, = struct.unpack('<I', read_ram(command, 0x02002340, 4))
        source, _, divider = struct.unpack('<III', read_ram(command, 0x08140018, 12))
        print(f'Clock status {status:#x} PLL {pll:#x} source {source:#x} divider {divider:#x}')
        check(status == 0x45470d00 and source == 0x03000000 and divider == 13
              and pll == 0xb8000000 | ((args.mhz//24)<<8), 'CPU clock change failed')
        probe = (OUT/'clock-probe.bin').read_bytes()
        check(0 < len(probe) <= 0xf00, 'invalid counter probe')
        upload(command, 0x44050000, probe)
        upload(command, 0x44050f00, bytes(24))
        command('exe', '0x44050000')
        freq, ticks, cycles = struct.unpack('<III', read_ram(command, 0x44050f0c, 12))
        check(freq in (0, 24000000) and ticks and cycles, 'unexpected counter state')
        measured = cycles*24/ticks
        print(f'CPU PLL configured for {args.mhz} MHz, measured {measured:.2f} MHz')
        check(abs(measured-args.mhz) < 2, 'measured CPU clock outside tolerance')
        return
    if args.action == 'nand-bench':
        from nand_timing import benchmark
        benchmark(command, read_ram, upload, OUT, args.reference, args.console, check)
        return
    if args.action == 'select':
        code = (OUT/'select.bin').read_bytes()
        check(0 < len(code) < 0x2ff8, 'invalid selection helper')
        upload(command, 0x44010000, code)
        upload(command, 0x44012ffc, bytes(4))
        start = time.monotonic()
        if args.console:
            import serial
            with serial.Serial(args.console, 115200, timeout=0.25, exclusive=True) as port:
                port.reset_input_buffer()
                command('exe', '0x44010000')
                log = b''
                while time.monotonic()-start < 150:
                    part = port.read(256)
                    if part:
                        print(part.decode(errors="replace").strip(),flush=True)
                    log += part
                    if not log and time.monotonic()-start>5:
                        print('No serial banner. Waiting on USB-only timing.',flush=True)
                        time.sleep(100)
                        break
                    if b'Selected ' in log or b'No image' in log:
                        break

        else:
            command('exe', '0x44010000')
            time.sleep(120)  # Keep FEL idle while the CPU is busy with PIO.
    if args.action in ('select', 'boot-selected'):
        status, = struct.unpack('<I', read_ram(command, 0x44012ffc, 4))
        if args.action == 'select':
            print(f'Selection returned {status:#x} in {time.monotonic()-start:.2f}s', flush=True)
        check(status in (0x45470b01,0x45470b02), 'no valid image')
        dev = status == 0x45470b01
        tree = (OUT/('dev.dtb' if dev else 'nand.dtb')).read_bytes()
        source = 'sd' if dev else 'nand'
        check(not args.expect or args.expect == source,
              f'expected {args.expect}, selected {source}')
        if args.reference and not dev:
            ref = args.reference.read_bytes()
            check(ref.startswith(b'ANDROID!'), 'invalid Android reference')
            size, = struct.unpack_from('<I', ref, 8)
            kernel = ref[2048:2048+size]
        else:
            kernel = (ROOT/'out/zImage').read_bytes()
        from linux_handoff import validate
        validate(kernel,tree)
        for base, data in [(0x43000000,tree),(0x43100000,kernel)]:
            for pos in range(0,len(data),1<<20):
                part = data[pos:pos+(1<<20)]
                check(read_ram(command,base+pos,len(part))==part, f'mismatch at {base+pos:#x}')
            print(hex(base),len(data),hashlib.sha256(data).hexdigest(),flush=True)
        print('Verified', 'SD override' if dev else 'NAND fallback')
        if args.action == 'boot-selected':
            import serial
            from launch import ENTRY as launcher, preflight, enter
            preflight(command, read_ram, selected=True)
            code = (OUT/'launch.bin').read_bytes()
            check(0 < len(code) <= 0xbf8 and len(code) % 4 == 0, 'bad launcher')
            # Preserve FDT property size and distinguish rehearsal from installed NAND.
            tag = b'ethergull_source=nand-sd'
            check(tree.count(tag) == 1, 'unexpected source tag')
            tree = tree.replace(tag, b'ethergull_source=fel-sd ')
            with serial.Serial(args.console, 115200, timeout=0.2, exclusive=True) as port:
                upload(command, launcher, code)
                upload(command, 0x43000000, tree)
                enter(command, port, 'selected-serial.log')
        return
    if args.action == 'audit':
        audit(command, args.reference, args.backup)
        return
    if args.action == 'rehearse':
        from launch import preflight
        preflight(command, read_ram)
        code = (OUT / 'rehearse.bin').read_bytes()
        check(0 < len(code) < 0x3000, 'invalid rehearsal loader')
        upload(command, 0x44010000, code)
        print('Starting direct SD boot. Verify login independently.', flush=True)
        command('exe', '0x44010000')
        return
    code = (OUT / 'nand.bin').read_bytes()
    check(0 < len(code) <= 0xbf8, 'invalid NAND helper')
    upload(command, ENTRY, code)
    def invoke(first):
        upload(command, ENTRY+0xbf8, struct.pack('<II', first, 0))
        command('exe', hex(ENTRY))
        status = read_ram(command, ENTRY+0xbfc, 4)
        check(status == struct.pack('<I', 0x45470800), 'NAND helper status '+status.hex())
        return read_ram(command, 0x44100000, 8)

    ident = invoke(0xffffffff)
    print('NAND ID and features:', ident.hex(), flush=True)
    if args.action == 'identify':
        return
    check(args.backup and not args.backup.exists(), 'specify a new --backup path')
    check(ident[:3] == bytes.fromhex('efaa22') and (ident[6] & 0xfe) == 0x18, 'unexpected NAND')
    def snapshot():
        result = bytearray()
        for first in range(0, 512, 16):
            check(invoke(first)[:7] == ident[:7], 'NAND ID or settings changed')
            result.extend(read_ram(command, 0x44100008, 16*2176))
        return bytes(result)

    raw = snapshot()
    check(snapshot() == raw, 'NAND readback unstable')
    with args.backup.open('xb') as backup:
        backup.write(raw)
    main_area = b''.join(raw[i:i+2048] for i in range(0, len(raw), 2176))
    print('Two matching reads, SHA256', hashlib.sha256(raw).hexdigest())
    print('Main area SHA256', hashlib.sha256(main_area).hexdigest())


if __name__ == '__main__':
    main()
