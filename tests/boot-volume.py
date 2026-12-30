#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run the actual update logic against ordinary files, never a device."""
from pathlib import Path
import struct
import subprocess
import tempfile
import zlib

root = Path(__file__).resolve().parents[1]
source = (root / 'experimental/lume/boot-volume.c').read_text()
cap = 80 * 126976


def bundle(route, version):
    dt = struct.pack('>II', 0xd00dfeed, 40) + bytes(32)
    kernel = bytes(36) + struct.pack('<III', 0x016f2818, 0, 49) + bytes([version])
    body = struct.pack('<III', route, len(dt), len(kernel)) + dt + kernel
    return b'EG01' + struct.pack('<I', zlib.crc32(body)) + body


with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    # Redirect all absolute paths into a private tree. Simulate UBI erasure.
    src = source.replace('"/sys/', '"sys/').replace('"/dev/ubi0_4"', '"live"')
    src = src.replace('ioctl(fd, UBI_IOCVOLUP, &size)', 'erase(fd)')
    src = src.replace('int main(', '''static int erase(int fd) {
        memset(live, 0xff, CAP);
        if (write(fd, live, CAP) != CAP) return -1;
        return lseek(fd, 0, SEEK_SET);
    }
    int main(''').replace('    sync();', '')
    (work/'test.c').write_text(src)
    subprocess.run(['cc', '-Wall', '-Wextra', '-Werror', 'test.c', '-o', 'test'], cwd=work, check=True)
    props = {'mtd/mtd4/name':'sys', 'mtd/mtd4/ecc_failures':'0',
             'ubi/ubi0/mtd_num':'4', 'ubi/ubi0/ro_mode':'1',
             'ubi/ubi0_4/name':'boot', 'ubi/ubi0_4/type':'dynamic',
             'ubi/ubi0_4/reserved_ebs':'80', 'ubi/ubi0_4/usable_eb_size':'126976',
             'ubi/ubi0_4/corrupted':'0', 'ubi/ubi0_4/upd_marker':'0'}
    for path, value in props.items():
        f = work/'sys/class'/path
        f.parent.mkdir(exist_ok=True, parents=True)
        f.write_text(value+'\n')
    old, new = bundle(2, 1), bundle(2, 2)
    (work/'old').write_bytes(old)
    volume = work/'live'
    volume.write_bytes(old.ljust(cap, b'\xff'))

    def run(mode, image, success=False):
        before = volume.read_bytes()
        (work/'new').write_bytes(image)
        result = subprocess.run(['./test', mode, 'old', 'new'], cwd=work, capture_output=True)
        assert (result.returncode == 0) == success, result
        if not success or mode == 'check':
            assert volume.read_bytes() == before

    run('check', new, True)
    run('install', new)
    (work/'sys/class/ubi/ubi0/ro_mode').write_text('0\n')
    for bad in [old, bundle(1, 2), new[:-1], new[:-1]+b'X']:
        run('install', bad)
    # Model update interruption at erase, a partial write, and a complete
    # payload with the UBI update marker still set. Never clear it in firmware.
    marker = work/'sys/class/ubi/ubi0_4/upd_marker'
    for length in (0, 20, len(new)//2, len(new)):
        marker.write_text('1\n')
        volume.write_bytes(new[:length].ljust(cap, b'\xff'))
        run('check', new)
        run('install', new)
        marker.write_text('0\n')
        run('install', new)
    volume.write_bytes(old.ljust(cap, b'\xff'))
    for fault in ('ubi/ubi0_4/corrupted', 'mtd/mtd4/ecc_failures', 'ubi/ubi0_4/upd_marker'):
        flag = work/'sys/class'/fault
        flag.write_text('1\n')
        run('install', new)
        flag.write_text('0\n')
    run('install', new, True)
    assert volume.read_bytes() == new.ljust(cap, b'\xff')
    run('install', new)
    print('Boot volume simulation passed, including corruption, read-only and stale backup refusal')
