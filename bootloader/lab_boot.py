# SPDX-License-Identifier: GPL-2.0-only
"""Isolated upstream Linux image pair and serial acceptance checks."""
from hashlib import sha256
from linux_handoff import ROOT, DTB, KERNEL, validate, check

IMAGES = ROOT/'build/upstream/images'
READY = b'EtherGull lab ready'
IO = (b'EtherGull lab IO verified', b'EtherGull backlight at ')


def pair(folder=IMAGES):
    kernel = (folder/'zImage').read_bytes()
    tree = (folder/'lume.dtb').read_bytes()
    expected = (f'{sha256(kernel).hexdigest()}  zImage\n'
                f'{sha256(tree).hexdigest()}  lume.dtb\n')
    check((folder/'SHA256SUMS').read_text()==expected, 'lab manifest mismatch')
    validate(kernel,tree)
    check(b'Luckfox Lume T153 (EtherGull RAM lab)\0' in tree, 'wrong lab DTB')
    return [(DTB,tree),(KERNEL,kernel)]


def verify(log):
    markers = (b'EtherGull Linux entry=43100000 dtb=43000000',
               b'6.18.71-ethergull-lab', b'Lume CPUs 0-3', READY)
    cursor = 0
    check(log.count(markers[0])==1, 'unexpected number of handoffs')
    for token in markers:
        pos = log.find(token,cursor)
        check(pos>=0, f'missing or disordered lab marker {token!r}')
        cursor = pos+len(token)
    check(b'24.00MHz (phys)' in log and b'EtherGull native SMP ready' in log,
          'lab timer or SMP unconfirmed')
    for marker in IO:
        check(marker in log, f'missing lab hardware evidence {marker!r}')
    for bad in (b'Kernel panic', b'HELLO! BOOT0', b'U-Boot 20', b'detected stall',
                b'kthread starved', b'Internal error:', b'BUG:', b'WARNING:'):
        check(bad not in log, f'lab boot fault {bad!r}')
