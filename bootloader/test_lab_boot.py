# SPDX-License-Identifier: GPL-2.0-only
"""Offline checks using the isolated lab artifacts and synthetic UART traces."""
from pathlib import Path
import subprocess
import tempfile

from lab_media import profile_pair

from lab_boot import IMAGES, check_clocks, pair, verify
from lab_cycle import capture

pair()
with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    for name in ('zImage', 'lume.dtb', 'SHA256SUMS'):
        (folder/name).write_bytes((IMAGES/name).read_bytes())
    with (folder/'zImage').open('ab') as f:
        f.write(b'!')
    try:
        pair(folder)
    except ValueError as exc:
        assert 'manifest mismatch' in str(exc)
    else:
        raise AssertionError('accepted damaged kernel')

good = b"""EtherGull Linux entry=43100000 dtb=43000000
Linux version 6.18.71-ethergull-lab
arch_timer: cp15 timer running at 24.00MHz (phys).
EtherGull native SMP ready
Lume CPUs 0-3
EtherGull lab ready
EtherGull backlight at 3.40s
EtherGull lab IO verified
"""
verify(good)
for broken in (good.replace(b'phys',b'virt'), good.replace(b'0-3',b'0'),
               good.replace(b'6.18.71',b'5.10.198'), good+b'Kernel panic', good+b'SPI transfer failed',
               good+b'rcu: detected stall', good+b'WARNING:', good[10:], good+good, good.replace(b"backlight",b"dark"),
               good.replace(b"IO verified",b"IO missing")):
    try:
        verify(broken)
    except ValueError:
        continue
    raise AssertionError('accepted incomplete or invalid evidence')
print('Lab checksum, kernel, SMP, timer and fault checks passed')

images = pair(fast=True)
profile = Path(__file__).resolve().parents[1]/'tests/bench/ethergull.ini'
staged = profile_pair(images, profile)
assert staged[1] == images[1]
archive = staged[2][1]
assert subprocess.check_output(['cpio', '--quiet', '-it'], input=archive) == b'etc/ethergull.ini\n'
assert subprocess.check_output(['cpio', '--quiet', '-i', '--to-stdout'], input=archive) == profile.read_bytes()
with tempfile.TemporaryDirectory() as tmp:
    invalid = Path(tmp)/'bad.ini'
    invalid.write_text('mode=active\neth0=maybe\n')
    try:
        profile_pair(images, invalid)
    except subprocess.CalledProcessError:
        pass
    else:
        raise AssertionError('accepted invalid temporary profile')
print('Temporary FEL profile validation and archive contents passed')

for fast in (False, True):
    regs = {0x02002340: 0xb8002a00 if fast else 0xb8001400,
            0x08140018: 0x03000000, 0x08140020: 13,
            0x03120100: 0x090c100a,
            0x03120064: 0x1d0054}
    check_clocks(regs.get,fast)
    for addr in regs:
        try:
            check_clocks(lambda a: regs[a] ^ int(a==addr), fast)
        except ValueError:
            continue
        raise AssertionError('accepted wrong clock settings')
for route, source in [('fast-sd', b'Fast SD / SD'), ('nand', b'NAND / NAND')]:
    cap = capture(route)
    cap.feed(b'DDR3 start\n'+source+b'\n',1)
    cap.feed(good,2)
    assert cap.result()['login']==1 and cap.result()['source']==0
