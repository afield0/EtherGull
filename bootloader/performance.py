# SPDX-License-Identifier: GPL-2.0-only
"""Run a bounded performance workload and verify results after cache shutdown."""
import struct
import time


def measure(command, read_ram, upload, root, out, args, check):
    import serial
    action = args.workload
    check(action and args.console, 'performance requires --workload and --console')
    expected = []
    if action == 'nand':
        check(args.reference, 'nand requires --reference')
        data = args.reference.read_bytes()
        check(data.startswith(b'ANDROID!') and 2048 < len(data) <= 80*126976, 'invalid NAND reference')
        size, = struct.unpack_from('<I', data, 8)
        check(48 <= size <= len(data)-2048, 'invalid kernel length in NAND reference')
        from compat import android_tree
        kernel = data[2048:2048+size]
        expected = [(0x43000000, android_tree((out/'nand.dtb').read_bytes(), kernel)),
                    (0x43100000, kernel)]
    elif action == 'sd':
        expected = [(0x43000000, (out/'dev.dtb').read_bytes()), (0x43100000, (root/'out/zImage').read_bytes())]
    if expected:
        from linux_handoff import validate
        validate(expected[1][1], expected[0][1])
    mode = ['ram', 'nand', 'sd'].index(action)*2 + int(args.cache)
    trial = args.spi_mhz is not None
    entry = 0x440a0000 if trial else 0x44080000
    code = (out/('spi-trial.bin' if trial else 'performance.bin')).read_bytes()
    check(0 < len(code) <= 0x2ff0, 'invalid performance helper')
    if trial:
        spi_before = read_ram(command, 0x02002f00, 8)
        check(spi_before == bytes(8), 'SPI0 is not idle')
        expected.append((0x41000000, data))
        settings = args.spi_mhz | (args.dma<<8) | (args.tuned<<9)
        print(f"{args.spi_mhz} MHz {'DMA' if args.dma else 'PIO'} tuned={args.tuned}", flush=True)
        upload(command, entry+0x2ff0, struct.pack('<I', settings))
        upload(command, entry+0x5000, bytes(40))
    upload(command, entry, code)
    upload(command, 0x44084000, bytes(44))
    upload(command, entry+0x2ff8, struct.pack('<II', mode, 0))
    fallback = False
    with serial.Serial(args.console, 115200, timeout=0.2, exclusive=True) as port:
        port.reset_input_buffer()
        start = time.monotonic()
        command('exe', hex(entry))
        while time.monotonic()-start < 35:
            line = port.readline().strip()
            if action == 'sd' and line == b'NAND mapped':
                fallback = True
            if line:
                print(line.decode(errors='replace'), flush=True)
            if line in (b'Perf OK', b'Perf failed'):
                break
    status, = struct.unpack('<I',read_ram(command,entry+0x2ffc,4))
    s, active, a, b, c, checksum, total, pll, mux, cpu, elapsed = struct.unpack(
        '<11I', read_ram(command, 0x44084000, 44))
    print(f'Status {status:#x} SCTLR {s:#x} -> {active:#x} DDR {pll:#x}/{mux:#x} CPU {cpu:#x}')
    if trial:
        check(read_ram(command, 0x02002f00, 8) == spi_before, 'SPI clock restore mismatch')
        trace = struct.unpack('<10I', read_ram(command, entry+0x5000, 40))
        print('SPI clock, DMA gates, pages, SPI/DMA status:', *(hex(v) for v in trace))
        for address, value in zip((0x02002704, 0x020025e0, 0x020025e4), trace[1:4]):
            check(read_ram(command, address, 4) == struct.pack('<I', value), 'DMA clock restore mismatch')
        pages = (len(data)+2047)//2048 if args.dma else 0
        check(trace[4] == pages, 'DMA page count mismatch')
    check(not fallback, 'No usable EGDEV.BIN. The loader tried NAND. SD timing discarded.')
    check(status==0x45470e00 and (active&5)==(5 if args.cache else 0), 'workload failed')
    check(0 < total <= elapsed, 'invalid timer result')
    print(f'{action} cache={args.cache} workload {total/24e6:.4f}s including setup/flush {elapsed/24e6:.4f}s', flush=True)
    if action=='ram':
        check(checksum == 0xfff00000, 'read checksum failed')
        print('8 MiB rates (MiB/s) write %.2f read %.2f copy %.2f' % tuple(8*24e6/v for v in (a,b,c)))
        for offset in (0, 0x400000, 0x7ff000):
            sample = struct.pack('<1024I', *((offset//4+i)^0x555aaaa5 for i in range(1024)))
            expected.append((0x46000000+offset,sample))
    if action=='nand':
        print(f'Scan and read {a/24e6:.4f}s check and unpack {(total-a)/24e6:.4f}s',flush=True)
    for addr, data in expected:
        for pos in range(0,len(data),1<<20):
            part=data[pos:pos+(1<<20)]
            check(read_ram(command,addr+pos,len(part))==part, f'mismatch at {addr+pos:#x}')
    print('USB readback verified', sum(len(data) for _,data in expected), 'bytes')
