# SPDX-License-Identifier: GPL-2.0-only
"""Compare read-only SPI modes using the same pinned image on every pass."""
import struct
import time


def benchmark(command, read_ram, upload, out, reference, console, check):
    import serial
    check(reference and reference.is_file() and console,
          "nand-bench requires --reference boot.img and --console")
    expected = reference.read_bytes()
    check(expected.startswith(b'ANDROID!') and 2048 < len(expected) <= 80*126976,
          'expected a pinned Android boot image')
    code = (out/'nand-bench.bin').read_bytes()
    check(0 < len(code) <= 0x2ff8, 'bad benchmark size')
    entry = 0x44010000
    upload(command, entry, code)
    with serial.Serial(console, 115200, timeout=0.1, exclusive=True) as port:
        for mode in (0, 2, 1, 3):
            label = f"{12 if mode&1 else 24} MHz x{4 if mode&2 else 1}"
            print(label, flush=True)
            upload(command, entry+0x2ff8, struct.pack('<II', mode, 0))
            port.reset_input_buffer()
            start = time.monotonic()
            command('exe', hex(entry))
            stamps = {}
            while time.monotonic()-start < 45:
                line = port.readline().strip()
                if not line:
                    continue
                now = time.monotonic()
                stamps[line] = now
                if line in (b'NAND failed', b'NAND verified'):
                    break
            check(b'NAND failed' in stamps or b'NAND verified' in stamps,
                  f'{label} no completion, UART markers {list(stamps)}')
            status, = struct.unpack('<I', read_ram(command, entry+0x2ffc, 4))
            if status != 0x45470c00 or b'NAND verified' not in stamps:
                print(f'{label} rejected, status {status:#x}, markers {list(stamps)}', flush=True)
                if not mode:
                    raise RuntimeError('single-lane control failed')
                continue
            a, b, c, d = [stamps[b'NAND '+key] for key in
                          (b'start', b'mapped', b'read', b'verified')]
            print(f'{label} scan {b-a:.3f}s data {c-b:.3f}s unpack {d-c:.3f}s '
                  f'total {d-a:.3f}s', flush=True)
            for pos in range(0, len(expected), 1 << 20):
                part = expected[pos:pos+(1 << 20)]
                check(read_ram(command, 0x41000000+pos, len(part)) == part,
                      f'{label} reference mismatch at offset {pos:#x}')
            print(f'{label} verified all {len(expected)} bytes', flush=True)
