# SPDX-License-Identifier: GPL-2.0-only
"""USB FEL backup of the two boot regions on the supported Lume layout."""
from hashlib import sha256
import os
import struct

from boot0_update import blocks, snapshot
from fel_test import check, read_ram
from install import nand_reference, read_volume
from nand_plan import BLOCK, audit

CAP = 80 * 126976


def eg01(volume):
    check(len(volume) == CAP and volume[:4] == b'EG01', 'expected a complete EG01 boot volume')
    tree_size, kernel_size = struct.unpack_from('<II', volume, 12)
    end = 20 + tree_size + kernel_size
    check(end <= CAP and volume[end:] == b'\xff'*(CAP-end), 'unexpected EG01 padding')
    tree, _ = nand_reference(volume[:end], b'')
    check(b'ethergull_source=nand\0' in tree, 'not a NAND device tree')
    return volume[:end]


def layout(raw):
    slots = blocks(raw)
    # The last six factory slots must be intact. Never reconstruct a physical
    # factory backup from the remaining copies on an already upgraded board.
    audit(slots[2]*8)
    check(slots[2:] == [slots[2]]*6, 'factory recovery slots differ')
    check(slots[0] == slots[1], 'mixed or interrupted loader migration')
    audit(slots[0]*8)
    return b''.join(slots)


def save(folder, files):
    folder.mkdir(mode=0o700)
    sums = []
    for name, data in files.items():
        target = folder/name
        with target.open('xb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        check(target.read_bytes() == data, 'backup readback failed')
        sums.append(f'{sha256(data).hexdigest()}  {name}\n')
    # Commit marker comes last. A partial backup has no valid manifest.
    with (folder/'SHA256SUMS').open('x') as f:
        f.writelines(sums)
        f.flush()
        os.fsync(f.fileno())
    fd = os.open(folder, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def capture(command, folder, reference=None):
    pin = reference.read_bytes() if reference else None
    sid = read_ram(command, 0x03006200, 16)
    check(sid not in (bytes(16), b'\xff'*16), 'invalid board ID')
    pages = snapshot(command, capture_only=True)
    main = layout(pages)
    check(snapshot(command, capture_only=True) == pages, 'Boot0 readbacks differ')
    print('Boot0 checked twice. Reading boot volume.', flush=True)
    volume = read_volume(command)
    files = {'board.sha256': (sha256(sid).hexdigest()+'\n').encode(),
             'boot0-pages.bin': pages, 'mtd0.bin': main, 'boot-volume.bin': volume}
    if volume.startswith(b'EG01'):
        payload = eg01(volume)
        files['boot.eg01'] = payload
    else:
        check(pin and pin.startswith(b'ANDROID!') and len(pin) <= CAP and
              volume == pin.ljust(CAP, b'\xff'), 'unknown boot volume, need exact Android reference')
        payload = pin
        files['boot.img'] = payload
    check(pin is None or pin == payload, 'installed image differs from reference')
    check(read_volume(command) == volume, 'boot volume readbacks differ')
    check(read_ram(command, 0x03006200, 16) == sid, 'board changed')
    save(folder, files)
    print('Verified Boot0 and logical boot volume backup', folder, flush=True)
