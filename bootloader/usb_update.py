#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""USB-only maintenance for an existing dual-loader EG01 Lume. Dry run by default."""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from bench import find_device
from fel_test import check, read_ram, require_park_free
from install import OUT, upload
import lab_boot
import lab_media
import launch
from linux_handoff import tool
from usb_backup import layout, CAP, eg01, BLOCK

HERE = Path(__file__).resolve().parent
LOADER = 'c2102344dfea664b395211dbaa55b323d7bf0466e6fe98a03cd3205a934b3cbf'
NAND_TREE = '68018533d9d49b5225d116550dc475a941c69913ac54890ad40fbfbb73748eac'


def digest(data):
    return sha256(data).hexdigest()


def verified(folder):
    names = ('board.sha256', 'boot0-pages.bin', 'mtd0.bin', 'boot-volume.bin', 'boot.eg01')
    files = {name: (folder/name).read_bytes() for name in names}
    manifest = ''.join(f'{digest(data)}  {name}\n' for name, data in files.items())
    check((folder/'SHA256SUMS').read_text() == manifest, 'invalid backup manifest')
    boot = layout(files['boot0-pages.bin'])
    check(boot == files['mtd0.bin'] and digest(boot[:65536]) == LOADER and
          boot[:BLOCK] == boot[BLOCK:2*BLOCK], 'expected two supported GPL loaders')
    check(eg01(files['boot-volume.bin']) == files['boot.eg01'], 'backup mismatch')
    return files


def prepare(images, previous, candidate, apply):
    tree = (lab_boot.IMAGES/'fast/nand.dtb').read_bytes()
    check(digest(tree) == NAND_TREE, 'unexpected NAND device tree')
    check(candidate == lab_media.bundle(2, tree, images[1][1]), 'candidate differs from RAM kernel')
    check(previous != candidate, 'already installed')
    check(eg01(previous.ljust(CAP, b'\xff')) == previous, 'bad previous image')
    if apply:
        images = lab_media.maintenance_pair(images)
    (base, dtb), kernel = images
    # Only the temporary FEL tree selects this executable. It never starts
    # network services or mounts a card. Only success requests a new FEL boot.
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/'ram.dtb'
        path.write_bytes(dtb)
        args = subprocess.check_output([tool('fdtget'), path, '/chosen', 'bootargs'], text=True).split()
        check('ethergull_source=fel' in args and [a for a in args if a.startswith('rdinit=')] == ['rdinit=/init'],
              'expected ordinary FEL tree')
        args.remove('rdinit=/init')
        subprocess.run([tool('fdtput'), '-t', 's', path, '/chosen', 'bootargs',
                        ' '.join(args+['rdinit=/update'])], check=True)
        dtb = path.read_bytes()
    script = f"""#!/bin/sh
set -eu
export PATH=/sbin:/bin:/usr/bin
/bin/busybox mount -t devtmpfs devtmpfs /dev
/bin/busybox mount -t proc proc /proc
/bin/busybox mount -t sysfs sysfs /sys
/bin/busybox --install -s /bin
echo 'EtherGull USB maintenance'
echo '{digest(previous)}  /previous' | sha256sum -c -
echo '{digest(candidate)}  /next' | sha256sum -c -
/sbin/eg-ubi
test "$(cat /sys/class/ubi/ubi0/ro_mode)" = {0 if apply else 1}
/sbin/eg-boot-volume {'install' if apply else 'check'} /previous /next
sync
exec /sbin/eg-fel
"""
    return lab_media.ram_files([(base, dtb), kernel],
                               {'previous': previous, 'next': candidate, 'update': script.encode()},
                               executable='update')


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--device', required=True, help='fresh FEL bus:device, card removed')
    cli.add_argument('--tool', default='sunxi-fel')
    cli.add_argument('--sudo', action='store_true')
    cli.add_argument('--backup', type=Path, required=True, help='new private directory')
    cli.add_argument('--previous', type=Path, required=True, help='exact installed EG01')
    cli.add_argument('--install-sha256', help='WRITE the boot volume only with this candidate digest')
    args = cli.parse_args()
    initial = find_device(None)
    check(initial and initial[1] == args.device, 'expected one matching FEL device')
    apply = args.install_sha256 is not None
    previous = args.previous.read_bytes()
    candidate = (lab_boot.IMAGES/'fast/nand-candidate.bin').read_bytes()
    print('Candidate SHA256', digest(candidate), flush=True)
    check(not apply or digest(candidate) == args.install_sha256, 'candidate digest mismatch')
    images = prepare(lab_boot.pair(fast=True), previous, candidate, apply)
    args.backup.mkdir(mode=0o700)
    flags = ['--tool', args.tool] + (['--sudo'] if args.sudo else [])

    def operation(device, *words):
        subprocess.run([sys.executable, '-B', HERE/'install.py', '--device', device, *flags, *words],
                       check=True)

    def command(*words):
        prefix = ['sudo', '-n'] if args.sudo else []
        return subprocess.check_output([*prefix, args.tool, '-d', args.device, *words], timeout=20)

    operation(args.device, 'init')
    for rate in ('480', '720', '1008'):
        operation(args.device, 'cpu-clock', '--mhz', rate)
    operation(args.device, 'capture', '--backup', args.backup/'before', '--reference', args.previous)
    before = verified(args.backup/'before')
    check(before['boot.eg01'] == previous, 'previous image changed')
    check(find_device(None) == initial, 'FEL device changed')
    require_park_free(command)
    launch.preflight(command, read_ram)
    lab_boot.check_clocks(lambda addr: int.from_bytes(read_ram(command, addr, 4), 'little'), True)
    code = (OUT/'launch.bin').read_bytes()
    check(0 < len(code) <= 0xbf8 and len(code)%4 == 0, 'invalid launcher')
    for address, data in images:
        for pos in range(0, len(data), 1 << 20):
            upload(command, address+pos, data[pos:pos+(1 << 20)])
        print('Verified RAM staging', hex(address), len(data), flush=True)
    upload(command, launch.ENTRY, code)
    print('Starting', 'NAND update' if apply else 'read-only rehearsal', flush=True)
    try:
        command('exe', hex(launch.ENTRY))
    except subprocess.SubprocessError:
        print('USB disconnected during Linux handoff. Waiting for new enumeration.', flush=True)
    deadline = time.monotonic()+240
    while time.monotonic() < deadline:
        time.sleep(1)
        new = find_device(initial[0])
        if new and new != initial:
            break
    else:
        raise RuntimeError('No fresh FEL return. Inspect the board before any further write.')
    operation(new[1], 'init')
    operation(new[1], 'capture', '--backup', args.backup/'after')
    after = verified(args.backup/'after')
    for name in ('board.sha256', 'boot0-pages.bin', 'mtd0.bin'):
        check(before[name] == after[name], 'board or Boot0 changed')
    check(after['boot.eg01'] == (candidate if apply else previous), 'wrong installed payload')
    print('Verified USB-only', 'installation' if apply else 'rehearsal', 'in FEL', new[1])


if __name__ == '__main__':
    main()
