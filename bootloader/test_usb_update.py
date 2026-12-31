# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the USB maintenance archive and interrupted backup cases offline."""
from hashlib import sha256
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

from usb_update import HERE, lab_boot, lab_media, prepare, verified
from usb_backup import save, eg01, CAP, BLOCK, layout
from nand_plan import PAGE, SPARE

from boot0_update import valid_features

assert valid_features(bytes.fromhex('001900'), capture_only=True)
assert not valid_features(bytes.fromhex('001900'))
for invalid in ('001901', '000900', '7c1902', 'ff1900'):
    assert not valid_features(bytes.fromhex(invalid), capture_only=True)

images = lab_boot.pair(fast=True)
candidate = (lab_boot.IMAGES/'fast/nand-candidate.bin').read_bytes()
previous = lab_media.bundle(2, (lab_boot.IMAGES/'fast/nand.dtb').read_bytes(),
                            images[1][1][:-1]+bytes([images[1][1][-1]^1]))
selector = (HERE.parent/'build/upstream-nand/ddr-selector.bin').read_bytes()
boot = selector.ljust(BLOCK, b'\xff')*8
pages = b''.join(boot[i:i+PAGE]+b'\xff'*SPARE for i in range(0,len(boot),PAGE))
assert layout(pages) == boot
volume = candidate.ljust(CAP, b'\xff')


def reject(fn, *args):
    try:
        fn(*args)
    except (ValueError, RuntimeError, FileNotFoundError):
        return
    raise AssertionError(f'{fn.__name__} accepted invalid inputs')


reject(layout, pages[:-1])
reject(layout, pages[:PAGE]+b'\0'+pages[PAGE+1:])
reject(eg01, volume[:-1]+b'\0')
reject(eg01, volume[:40]+bytes([volume[40]^1])+volume[41:])
reject(prepare, images, candidate, candidate, False)
reject(prepare, images, candidate, previous, True)
with tempfile.TemporaryDirectory() as tmp:
    backup = Path(tmp)/'backup'
    save(backup, {'board.sha256': b'a'*64+b'\n', 'boot0-pages.bin': pages,
                  'mtd0.bin': boot, 'boot-volume.bin': volume, 'boot.eg01': candidate})
    # The updater pins the archived bench loader. The synthetic backup uses
    # the local build, whose hash can vary with the toolchain.
    with patch('usb_update.LOADER', '0'*64):
        reject(verified, backup)
    with patch('usb_update.LOADER', sha256(selector).hexdigest()):
        assert verified(backup)['boot.eg01'] == candidate
        (backup/'boot.eg01').write_bytes(previous)
        reject(verified, backup)
        (backup/'SHA256SUMS').unlink()
        reject(verified, backup)
    for apply in (False, True):
        (_, tree), (_, kernel), (_, archive) = prepare(images, previous, candidate, apply)
        assert kernel == images[1][1] and b'rdinit=/update\0' in tree
        path = Path(tmp)/'ram.dtb'
        path.write_bytes(tree)
        props = subprocess.check_output([lab_media.tool('fdtget'), '-p', path,
            '/spi@4025000/flash@0/partitions/partition@720000']).split()
        assert (b'read-only' in props) != apply
        subprocess.run(['cpio','-idmu','--quiet'], input=archive, cwd=tmp, check=True)
        update = Path(tmp)/'update'
        assert update.stat().st_mode & 0o100
        subprocess.run(['sh','-n',update],check=True)
        assert ('eg-boot-volume install' in update.read_text()) == apply
        assert (Path(tmp)/'next').read_bytes() == candidate
        assert (Path(tmp)/'previous').read_bytes() == previous
print('USB backup, damaged inputs, read-only rehearsal and maintenance archive passed')
