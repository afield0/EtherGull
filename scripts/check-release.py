#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check the exported sources and unpacked initramfs for key material."""
import mmap
from pathlib import Path
import re
import sys

# The TLS parser in eg-curl contains C strings for PEM delimiters, terminated
# immediately by NUL. Reject a delimiter followed by anything else, even EOF.
PRIVATE = re.compile(rb'-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----(?!\x00)')
KEYFILE = re.compile(r'^(?:id_(?:rsa|dsa|ecdsa|ed25519)|ssh_host_.*|authorized_keys|ssh\.pub|.*\.(?:key|p12|pfx))$', re.I)


def check(path):
    if path.is_symlink() or KEYFILE.fullmatch(path.name):
        raise SystemExit(f'Unexpected release entry: {path}')
    if path.stat().st_size:
        with path.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
            if PRIVATE.search(data):
                raise SystemExit(f'Possible private key in {path}')


def sources(folder):
    for child in folder.iterdir():
        if child.is_symlink() or not child.is_dir():
            check(child)
        elif child != Path('build'):
            sources(child)


if __name__ == '__main__':
    if not Path('RELEASE').exists() or len(sys.argv) != 3:
        sys.exit('Use inside a release export with INITRAMFS IMAGE arguments')
    sources(Path('.'))
    for name in sys.argv[1:]:
        check(Path(name))
