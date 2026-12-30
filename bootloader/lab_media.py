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
        if route == 1:
            args.append('ethergull_splash=0')
        args.append('loglevel=4')
        if route == 2:
            # Installed NAND loader matches this exact bootargs suffix.
            args.append('ethergull_splash=0')
        args.append('ethergull_source='+source)
        subprocess.run([tool('fdtput'),'-t','s',path,'/chosen','bootargs',' '.join(args)],check=True)
        if route:
            candidate = bundle(route,path.read_bytes(),kernel)
            dest = folder/('EGLAB.BIN' if route==1 else 'nand-candidate.bin')
            dest.write_bytes(candidate)
            print(dest, len(candidate))
    (folder/'zImage').write_bytes(kernel)
    (folder/'SHA256SUMS').write_text(''.join(
        f'{hashlib.sha256((folder/n).read_bytes()).hexdigest()}  {n}\n' for n in ('zImage','lume.dtb')))


def maintenance_pair(images):
    """Change only the RAM copy. Never package a writable SD or NAND DTB."""
    import tempfile
    from pathlib import Path
    (addr, tree), kernel = images
    if b'ethergull_source=fel\0' not in tree:
        raise ValueError('maintenance needs a FEL tree')
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/'maint.dtb'
        path.write_bytes(tree)
        node = '/spi@4025000/flash@0/partitions/partition@720000'
        reg = subprocess.check_output([tool('fdtget'), '-t', 'x', path, node, 'reg']).split()
        if reg != [b'720000', b'f8e0000']:
            raise ValueError('unexpected sys partition')
        subprocess.run([tool('fdtput'), '-d', path, node, 'read-only'], check=True)
        tree = path.read_bytes()
        validate(kernel[1], tree)
        return [(addr, tree), kernel]


def staging(images):
    """Attach a data-only initramfs for manual, on-board SD provisioning."""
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
    return ram_files(images, {'EGLAB.BIN':card, 'standalone.bin':loader})


def profile_pair(images, profile):
    """Provide the same INI parser with a temporary card-free FEL profile."""
    from linux_handoff import ROOT
    if not profile.is_file() or not 0 < profile.stat().st_size <= 4096:
        raise ValueError('expected a 1–4096 byte profile')
    data = profile.read_bytes()
    if b'\0' in data or b'ethergull_source=fel\0' not in images[0][1]:
        raise ValueError('invalid profile or non-FEL device tree')
    subprocess.run([ROOT/'firmware/overlay/usr/bin/eg-profile', '/dev/stdin'],
                   input=data, check=True)
    return ram_files(images, {'etc/ethergull.ini':data})


def ram_files(images, files, *, executable=None):
    import tempfile
    from pathlib import Path
    (dt_addr, tree), (kernel_addr, kernel) = images
    start = 0x46000000
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name, data in files.items():
            path = folder/name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(data)
            if name == executable:
                path.chmod(0o700)
        cpio = subprocess.check_output(['cpio','--quiet','-o','-H','newc','--owner=0:0'],
                                       input=''.join(name+'\n' for name in files).encode(),cwd=folder)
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
