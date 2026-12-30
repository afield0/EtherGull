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

from fel_test import check, run, read_ram, require_park_free

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build/bootloader'
ENTRY = 0x44001000


def nand_reference(ref,tree):
    """Parse an archived NAND payload for independent FEL readback checks."""
    from linux_handoff import validate
    if ref.startswith(b'EG01'):
        import zlib
        check(20<=len(ref)<=80*126976, 'bad EG01 size')
        crc,route,d,k=struct.unpack_from('<4I',ref,4)
        check(route==2 and d+k+20==len(ref) and zlib.crc32(ref[8:])==crc,
              'bad NAND route, size or checksum')
        tree,kernel=ref[20:20+d],ref[20+d:]
    else:
        check(ref.startswith(b'ANDROID!') and len(ref)>=2048, 'invalid Android reference')
        size, = struct.unpack_from('<I',ref,8)
        kernel=ref[2048:2048+size]
        from compat import android_tree
        tree=android_tree(tree,kernel)
    validate(kernel,tree)
    return tree,kernel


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
    captured = read_volume(command, expected)
    if backup:
        with backup.open('xb') as f:
            f.write(captured)
        backup.chmod(0o600)
    print('Installed boot image verified', len(captured), hashlib.sha256(captured).hexdigest())


def read_volume(command, expected=None):
    # A full capture preserves the erased tail of the 80-LEB boot volume.
    leb = 126976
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
    used = [x for x in mapping if x]
    check(used and all(57 <= x < 2048 for x in used) and len(set(used)) == len(used),
          'missing, invalid or duplicate boot mapping')
    size = len(expected) if expected is not None else len(mapping)*leb
    count = (size+leb-1)//leb
    print(f'Boot volume: {len(used)} mapped blocks, inspecting {count}', flush=True)
    captured = bytearray()
    for index in range(count):
        start = index*leb
        length = min(leb, size-start)
        if mapping[index]:
            invoke(2048+index)
            data = read_ram(command, 0x44100000, length)
        else:
            check(expected is None, 'incomplete boot map')
            data = b'\xff'*length
        if expected is not None:
            check(data == expected[start:start+length],
                  f'boot payload mismatch at LEB {index}, PEB {mapping[index]}')
        captured.extend(data)
        if not index%8:
            print(f'Checked {index+1}/{count} logical blocks', flush=True)
    return bytes(captured)


def cpu_snapshot(command):
    base = 0x4b000
    code = (OUT/'cpu-snapshot.bin').read_bytes()
    check(0 < len(code) <= 0xb80 and len(code)%4 == 0, 'invalid snapshot helper')
    saved = read_ram(command, base, 4096)
    try:
        upload(command, base, code.ljust(4096, b'\0'))
        command('exe', hex(base))
        data = read_ram(command, base+0xb80, 128)
        check(struct.unpack_from('<I', data, 124)[0] == 0x45471000, 'snapshot failed')
        values = struct.unpack_from('<12I', data)
        print(f'MPIDR {values[0]:#010x}')
        addresses = [0x07050070+i*4 for i in range(4)] + [0x09010060+i*4 for i in range(4)]
        for address, value in zip(addresses+[0x090100c8, 0x090100f8, 0x090100fc], values[1:]):
            print(f'{address:#010x} {value:#010x}')
    finally:
        upload(command, base, saved)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device', required=True)
    parser.add_argument('--tool', default='sunxi-fel')
    parser.add_argument('--sudo', action='store_true')
    parser.add_argument('action', choices=['init', 'init933', 'init-fast', 'identify', 'backup', 'capture', 'rehearse', 'audit', 'select', 'boot-selected', 'nand-bench', 'cpu-clock', 'cpu-snapshot', 'secondary', 'boot-smp', 'boot-lab', 'performance'])
    parser.add_argument('--core', type=int, choices=[1,2,3])
    parser.add_argument('--backup', type=Path)
    parser.add_argument('--expect', choices=['sd','nand'], help='fail if selection differs')
    parser.add_argument('--log', type=Path, help='new boot-smp UART log')
    parser.add_argument('--console', help='optional read-only console for selection timing')
    parser.add_argument('--reference', type=Path, help='known installed boot.img to compare')
    parser.add_argument('--workload', choices=['ram','nand','sd'])
    parser.add_argument('--spi-mhz', type=int, choices=[24,48,60,80,96,100])
    parser.add_argument('--fast', action='store_true', help='use the cached selector or NAND handoff')
    selectors = parser.add_mutually_exclusive_group()
    selectors.add_argument('--upstream-nand', action='store_true', help='test the EG01-only NAND selector via FEL')
    selectors.add_argument('--ddr-selector', action='store_true', help='test the embedded DDR selector via FEL')
    parser.add_argument('--dma', action='store_true')
    parser.add_argument('--tuned', action='store_true', help='use bench Lume 100 MHz sample tap')
    parser.add_argument('--cache', action='store_true')
    parser.add_argument('--mhz', type=int, choices=[480,720,1008,1200])
    parser.add_argument('--maintenance', action='store_true', help='FEL only: enable writes to the bench sys partition')
    parser.add_argument('--profile', type=Path, help='temporary card-free FEL ethergull.ini')
    parser.add_argument('--stage-card', action='store_true', help='include the lab card files in RAM only')
    args = parser.parse_args()
    if args.profile and (args.action!='boot-lab' or not args.fast or args.maintenance or args.stage_card):
        parser.error('--profile requires boot-lab --fast without maintenance or card staging')
    if args.maintenance and (args.action!='boot-lab' or not args.fast or args.stage_card):
        parser.error('--maintenance requires boot-lab --fast without --stage-card')
    if args.stage_card and (args.action!='boot-lab' or not args.fast):
        parser.error('--stage-card requires boot-lab --fast')
    if args.log and (args.action not in ('boot-smp','boot-lab') or args.log.exists()):
        parser.error('--log requires boot-smp or boot-lab and a new path')
    if (args.ddr_selector or args.upstream_nand) and not (args.fast and args.action=='select' and args.reference and args.expect=='nand'):
        parser.error('embedded selector requires select --fast --expect nand --reference')
    if (args.action=='secondary') != (args.core is not None):
        parser.error('secondary requires --core')
    if args.fast and args.action not in ('select', 'boot-selected', 'boot-lab'):
        parser.error('--fast requires select, boot-selected or boot-lab')
    if args.spi_mhz or args.dma or args.tuned:
        if not (args.action=='performance' and args.workload=='nand' and args.cache and args.spi_mhz):
            parser.error('SPI trials require performance --workload nand --cache --spi-mhz')
        if args.tuned and args.spi_mhz!=100:
            parser.error('--tuned requires 100 MHz')
    if (args.action == 'cpu-clock') != (args.mhz is not None):
        parser.error('cpu-clock and --mhz must be used together')
    if args.expect and args.action not in ('select', 'boot-selected'):
        parser.error('--expect requires select or boot-selected')
    if args.action == 'boot-selected':
        if args.fast:
            if args.expect != 'nand' or not args.reference or not args.console:
                parser.error('fast boot requires --expect nand, --reference and --console')
        elif args.expect != 'sd' or not args.console:
            parser.error('boot-selected requires --expect sd and --console')
    check(re.fullmatch(r'[0-9]{1,3}:[0-9]{1,3}', args.device), 'expected USB bus:device')

    def command(*words):
        prefix = ['sudo', '-n'] if args.sudo else []
        return subprocess.check_output([*prefix, args.tool, '-d', args.device, *words], timeout=15)

    version = command('version')
    print(version.decode().strip(), flush=True)
    check(re.search(rb'AWUSBFEX soc=0*1922\b', version) and b'scratchpad=00068000' in version,
          'unexpected FEL ROM')
    if args.action == 'cpu-snapshot':
        cpu_snapshot(command)
        return
    if args.action != 'secondary':
        require_park_free(command)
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
    if args.action in ('init','init-fast'):
        chain = 'chain-fast.bin' if args.action=='init-fast' else 'chain.bin'
        print(run(command, None, (OUT / chain).read_bytes(),
                  payload=(OUT / 'stage2.bin').read_bytes()))
        return
    for addr, mask, expected in [(0x02002c0c, 0x10001, 0x10001), (0x03120004, 7, 1),
                                 (0x44000bfc, 0xffffffff, 0x45470500)]:
        check(int.from_bytes(read_ram(command, addr, 4), 'little') & mask == expected,
              'run init in a fresh FEL session first')
    if args.action in ('boot-smp','boot-lab'):
        from smp_boot import boot
        check(args.console, 'kernel launch requires --console')
        from launch import LoginTimeout
        try:
            boot(command, read_ram, upload, args.console, args.log, lab=args.action=='boot-lab',
                 fast=args.fast, stage_card=args.stage_card, maintenance=args.maintenance, profile=args.profile)
        except LoginTimeout as exc:
            print(exc)
            raise SystemExit(75) from exc
        return
    if args.action == 'secondary':
        require_park_free(command, args.core)
        from core_test import start
        start(command, read_ram, upload, OUT, args.core, check)
        return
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
    selector = 0x440b0000 if args.fast else 0x44010000
    if args.action == 'select':
        if args.ddr_selector or args.upstream_nand:
            folder = OUT.parent/'upstream-nand' if args.upstream_nand else OUT
            code = (folder/'ddr-media.bin').read_bytes()
            check((folder/'ddr-selector.bin').read_bytes().count(code)==1, 'selector not embedded')
        else:
            code = (OUT/('fast-select.bin' if args.fast else 'select.bin')).read_bytes()
        check(0 < len(code) < 0x2ff8, 'invalid selection helper')
        # Both selectors overwrite the same staged payloads. Invalidate any
        # earlier boot-selected authorization before running either helper.
        upload(command, 0x44012ffc, bytes(4))
        if args.fast:
            upload(command, selector+0x2ffc, bytes(8))
        upload(command, selector, code)
        start = time.monotonic()
        if args.console:
            import serial
            with serial.Serial(args.console, 115200, timeout=0.25, exclusive=True) as port:
                port.reset_input_buffer()
                command('exe', hex(selector))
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
            command('exe', hex(selector))
            time.sleep(120)  # Keep FEL idle while the CPU is busy with PIO.
    if args.action in ('select', 'boot-selected'):
        status, = struct.unpack('<I', read_ram(command, selector+0x2ffc, 4))
        if args.action == 'select':
            if args.fast:
                ticks, = struct.unpack('<I', read_ram(command, selector+0x4000, 4))
                print(f'Cached selector {ticks/24e6:.4f}s')
            print(f'Selection returned {status:#x} in {time.monotonic()-start:.2f}s', flush=True)
        check(status in (0x45470b01,0x45470b02), 'no valid image')
        dev = status == 0x45470b01
        source = 'sd' if dev else 'nand'
        check(not args.expect or args.expect == source,
              f'expected {args.expect}, selected {source}')
        if args.reference and not dev:
            ref = args.reference.read_bytes()
            if args.upstream_nand:
                check(ref.startswith(b'EG01'), 'upstream NAND requires an EG01 reference')
            tree,kernel=nand_reference(ref,b'' if ref.startswith(b'EG01') else (OUT/'nand.dtb').read_bytes())
        else:
            tree = (OUT/('dev.dtb' if dev else 'nand.dtb')).read_bytes()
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
            if args.fast:
                import zlib
                entry = 0x440c0000
                code = (OUT/'fast-boot.bin').read_bytes()
                check(0 < len(code) < 0x2ff8 and len(code)%4 == 0, 'bad fast launcher')
                check(read_ram(command, 0x02002f00, 8) == bytes(8), 'SPI0 is busy')
                expected = struct.pack('<4I', len(tree), zlib.crc32(tree), len(kernel), zlib.crc32(kernel))
                upload(command, entry+0x4000, expected)
                upload(command, entry, code)
                upload(command, selector+0x2ffc, bytes(4))
                quiet = b' loglevel=4 maxcpus=' in tree
                filename = 'quiet-nand-serial.log' if quiet else 'fast-nand-serial.log'
                with serial.Serial(args.console, 115200, timeout=0.2, exclusive=True) as port:
                    enter(command, port, filename, entry=entry,
                          evidence=b'FEL / NAND verified', quiet_nand=quiet)
                if quiet:
                    print('Quiet NAND login confirmed. Check dmesg and CPU online state separately.')
                elif b'maxcpus=4 ' in tree:
                    from smp_boot import check_smp
                    check_smp((OUT/filename).read_bytes())
                    print('Verified native four-core NAND boot from FEL')
                return
            code = (OUT/'launch.bin').read_bytes()
            check(0 < len(code) <= 0xbf8 and len(code) % 4 == 0, 'bad launcher')
            # Preserve FDT property size and distinguish rehearsal from installed NAND.
            tag = b'ethergull_source=nand-sd'
            check(tree.count(tag) == 1, 'unexpected source tag')
            tree = tree.replace(tag, b'ethergull_source=fel-sd ').replace(
                b' loglevel=4 maxcpus=', b' loglevel=7 maxcpus=')
            with serial.Serial(args.console, 115200, timeout=0.2, exclusive=True) as port:
                upload(command, launcher, code)
                upload(command, 0x43000000, tree)
                enter(command, port, 'selected-serial.log')
        return
    if args.action == 'capture':
        from usb_backup import capture
        check(args.backup and not args.backup.exists(), 'use a new --backup directory')
        capture(command, args.backup, args.reference)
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
