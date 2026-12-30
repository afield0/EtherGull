#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Pin accepted local Android v2 images and generate a compact direct DTB recipe."""
import argparse
import difflib
import hashlib
import struct
import zlib
from pathlib import Path
from linux_handoff import ROOT, validate


def chunks(blob):
    return [blob[i:i+4] for i in range(0, len(blob), 4)]


def recipe(base, direct):
    # Emit literal gaps and checked copies from the existing board tree.
    out = bytearray()
    pos = 0
    for a,b,n in difflib.SequenceMatcher(None, chunks(base), chunks(direct)).get_matching_blocks():
        start = min(b*4, len(direct))
        literal = direct[pos:start]
        size = min(n*4, len(direct)-start)
        out.extend(struct.pack('<III', len(literal), a*4 if size else 0, size))
        out.extend(literal)
        pos = start+size
    if len(out)>16384:
        raise ValueError("tree recipe exceeds SRAM budget")
    return out


def android_tree(direct, kernel):
    # Older pinned kernels predate the native CPU method. Keep their boot
    # limit at one CPU without changing the size of the DTB or its recipe.
    if direct.count(b'maxcpus=4 ') != 1:
        raise ValueError("missing unique production CPU limit")
    # The installed build 27 also carries the native T153 SMP entry.
    native_production = '217289ebd16ede453188fd2a80a38a07539d1d6fdb689c8c797eac4d66bd7899'
    native27 = 'f0b0b66ddda4cb411ee6d4aa5f8ddcb468a5fc5a08c2821b275640720e9676d6'
    if kernel != (ROOT/'out/zImage').read_bytes() and hashlib.sha256(kernel).hexdigest() not in (native27,native_production):
        return direct.replace(b'maxcpus=4 ', b'maxcpus=1 ')
    return direct


def generate(paths, dest):
    base = (ROOT/'out/lume.dtb').read_bytes()
    direct = (ROOT/'build/bootloader/nand.dtb').read_bytes()
    lines = ['static const struct pinned { word size, crc, kernel, dt, cpus, tree_crc; } known[] = {']
    for path in paths:
        data = path.read_bytes()
        size, _, ram, _, second, _, _, page, version = struct.unpack_from('<9I', data, 8)
        offset = page + ((size+2047)//2048)*2048
        if (data[:8]!=b'ANDROID!' or (ram,second,page,version)!=(0,0,2048,2) or
                len(data)>80*126976 or data[offset:offset+len(base)]!=base):
            raise ValueError(f'unsupported Android layout or board DTB: {path}')
        tree = android_tree(direct, data[page:page+size])
        validate(data[page:page+size],tree)
        cpus = 4 if tree == direct else 1
        lines.append(f'    {{{len(data)},0x{zlib.crc32(data):08x}u,{size},{offset},{cpus},0x{zlib.crc32(tree):08x}u}},')
    lines += ['};', f'#define BASE_SIZE {len(base)}', f'#define DIRECT_SIZE {len(direct)}',
              f'#define CPU_LIMIT {direct.index(b"maxcpus=4 ")+8}',
              'static const byte recipe[] = {'+', '.join(map(str,recipe(base,direct)))+'};']
    dest.write_text('\n'.join(lines)+'\n')


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('dest', type=Path)
    cli.add_argument('images', type=Path,nargs='+')
    args=cli.parse_args()
    generate(args.images,args.dest)
