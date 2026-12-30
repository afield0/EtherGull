#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Derive 1008 MHz RAM, SD and offline NAND candidates without opening a device."""
import hashlib
import struct
import subprocess
import zlib

from lab_boot import IMAGES, pair
from linux_handoff import tool, validate


def bundle(route, tree, kernel):
    validate(kernel, tree)
    body = struct.pack('<III', route, len(tree), len(kernel)) + tree + kernel
    if len(body)+8 > 80*126976:
        raise ValueError('exceeds NAND loader staging capacity')
    return b'EG01'+struct.pack('<I', zlib.crc32(body))+body


def build():
    (_, original), (_, kernel) = pair()
    folder = IMAGES/'fast'
    folder.mkdir(exist_ok=True)
    for source, name, route in [('fel','lume.dtb',0), ('sd','sd.dtb',1), ('nand','nand.dtb',2)]:
        path = folder/name
        path.write_bytes(original)
        for i in range(4):
            subprocess.run([tool('fdtput'),'-t','u',path,f'/cpus/cpu@{i}',
                            'clock-frequency','1008000000'],check=True)
        args = subprocess.check_output([tool('fdtget'),path,'/chosen','bootargs'],text=True).split()
        args.remove('earlycon=uart8250,mmio32,0x02600000')
        args.remove('loglevel=8')
        args.remove('ethergull_source=fel')
        args.extend(['loglevel=4','ethergull_source='+source])
        subprocess.run([tool('fdtput'),'-t','s',path,'/chosen','bootargs',' '.join(args)],check=True)
        if route:
            candidate = bundle(route,path.read_bytes(),kernel)
            dest = folder/('EGLAB.BIN' if route==1 else 'nand-candidate.bin')
            dest.write_bytes(candidate)
            print(dest, len(candidate))
    (folder/'zImage').write_bytes(kernel)
    (folder/'SHA256SUMS').write_text(''.join(
        f'{hashlib.sha256((folder/n).read_bytes()).hexdigest()}  {n}\n' for n in ('zImage','lume.dtb')))


def staging(images):
    """Attach a data-only initramfs for manual, on-board SD provisioning."""
    from pathlib import Path
    import tempfile
    from linux_handoff import ROOT
    import image
    (dt_addr, tree), (kernel_addr, kernel) = images
    source = IMAGES/'fast'
    card = (source/'EGLAB.BIN').read_bytes()
    if card != bundle(1,(source/'sd.dtb').read_bytes(),kernel):
        raise ValueError('stale lab SD bundle')
    loader = (ROOT/'build/upstream/loader/ddr-card.bin').read_bytes()
    image.verify(loader)
    if b'EGLAB   BIN' not in loader:
        raise ValueError('expected SD-only lab loader')
    start = 0x46000000
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder/'EGLAB.BIN').write_bytes(card)
        (folder/'standalone.bin').write_bytes(loader)
        cpio = subprocess.check_output(['cpio','--quiet','-o','-H','newc','--owner=0:0'],
                                       input=b'EGLAB.BIN\nstandalone.bin\n',cwd=folder)
        if len(cpio)>0x1000000:
            raise ValueError('staging overflow')
        dtb = folder/'install.dtb'
        dtb.write_bytes(tree)
        for key, value in [('start',start),('end',start+len(cpio))]:
            subprocess.run([tool('fdtput'),'-t','u',dtb,'/chosen','linux,initrd-'+key,str(value)],check=True)
        tree = dtb.read_bytes()
        validate(kernel, tree)
    return [(dt_addr,tree),(kernel_addr,kernel),(start,cpio)]


if __name__=='__main__':
    build()
