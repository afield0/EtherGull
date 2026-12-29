#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Stage SD files via temporary T153 reader at stopped NAND U-Boot. Never boot."""
import argparse
from pathlib import Path
import runpy
import zlib

root = Path(__file__).resolve().parents[1]
ram = runpy.run_path(str(root / 'scripts/stage-ram.py'))
command, require = ram['command'], ram['require']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', help='Stopped U-Boot console, omit for offline checks')
    args = parser.parse_args()
    reader = (root / 'build/bootloader/sd.bin').read_bytes()
    require(0 < len(reader) <= 0x100000, 'Invalid reader size')
    payloads = ram['images']()
    if not args.port:
        return
    import serial
    with serial.Serial(args.port, 115200, timeout=3, exclusive=True) as port:
        info = command(port, 'bdinfo')
        require(all(v in info for v in (b'0x40000000', b'0x08000000', b'0x44e18000')),
                'Unexpected RAM layout')
        require(b'Luckfox Lume' in command(port, 'fdt print / model'), 'Wrong board')
        ram['send'](port, 0x42800000, reader)
        port.timeout = 40
        reply = command(port, 'go 42800000')
        print(reply.decode(errors='replace'))
        require(b'zImage loaded' in reply and b'rc = 0x0' in reply, 'SD read failed')
        port.timeout = 5
        for address, data in payloads:
            reply = command(port, f'crc32 {address:x} {len(data):x}')
            require(f'==> {zlib.crc32(data):08x}'.encode() in reply.lower(),
                    'SD payload differs from local build')
    print('Verified both files. At the U-Boot prompt use:')
    print('fdt addr 43000000 40000')
    print('setenv bootargs console=ttyAS0,115200 clk_ignore_unused rdinit=/init mem=128M cma=8M loglevel=4 ethergull_source=uboot-sd')
    print('bootz 43100000 - 43000000')


if __name__ == '__main__':
    main()
