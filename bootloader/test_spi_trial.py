# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the ARM SPI trial against a DMA completion and fault model."""
from pathlib import Path
import struct
import subprocess
import sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_SP, UC_ARM_REG_PC, UC_ARM_REG_LR

out = Path(sys.argv[1])
symbols = {name: int(addr, 16) for addr, _, name in
           (line.split() for line in subprocess.check_output(
               [sys.argv[2], '--defined-only', out/'spi-trial.elf'], text=True).splitlines())}
base = symbols['fel_entry']
spi, dma, buf = 0x04025000, 0x03001000, 0x41000000
bus, mbus, access = 0x02002704, 0x020025e0, 0x020025e4
desc, page = 0x44110000, 0x44111000
payload = bytes(range(256))*8


def run(fault):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for addr in (spi, dma, bus & ~4095, desc, page, buf):
        cpu.mem_map(addr, 4096)
    cpu.mem_map(base, 0x6000)
    cpu.mem_write(base, (out/'spi-trial.bin').read_bytes())

    def word(addr):
        return int.from_bytes(cpu.mem_read(addr, 4), 'little')

    def put(addr, val):
        cpu.mem_write(addr, struct.pack('<I', val))

    def call(name):
        cpu.reg_write(UC_ARM_REG_SP, base+16384)
        cpu.reg_write(UC_ARM_REG_LR, base)
        cpu.reg_write(UC_ARM_REG_R0, buf)
        cpu.emu_start(symbols[name], base, count=4000000)
        assert cpu.reg_read(UC_ARM_REG_PC) == base
        return cpu.reg_read(UC_ARM_REG_R0)

    def write(cpu, kind, addr, size, val, user):
        if addr == spi+0x200:
            assert size == 4 and val == 0x6b
        if addr != spi+8 or not val >> 31:
            return
        assert word(spi+0x200) == 0x6b and word(spi+0x18) == 0x140
        assert [word(spi+i) for i in (48, 52, 56)] == [2052, 4, 0x20000004]
        assert word(dma+0x100) == 1 and word(dma+0x108) == desc
        assert struct.unpack('<6I', cpu.mem_read(desc, 24)) == (
            0x04c005d6, spi+0x300, page, 2048, 0x108, 0xfffff800)
        cpu.mem_write(page, payload)
        put(spi+0x14, 0x1100 if fault == 'fifo' else 0x1000)
        put(dma+0x138, {'timeout': 0, 'error': 8}.get(fault, 4))
        put(dma+0x118, 4 if fault == 'short' else 0)
        put(dma+0x100, 0)

    def read(cpu, kind, addr, size, val, user):
        put(addr, word(addr) & 0x7fffffff)

    cpu.hook_add(UC_HOOK_MEM_WRITE, write, None, spi, spi+4095)
    cpu.hook_add(UC_HOOK_MEM_READ, read, None, spi+8, spi+8)
    put(base+0x2ff0, 0x150)
    assert not call('trial_clock')
    put(0x020020a0, 0xb8216310)
    for cfg, rate in [(70, 0), (0x250, 0), (0x264, 0x82000002), (0x150, 0x81000005)]:
        put(base+0x2ff0, cfg)
        assert call('trial_clock') == rate
    put(mbus, 4)
    put(access, 0x38bc7800)
    put(bus, 0x10001)
    assert not call('trial_start') and word(bus) == 0x10001
    put(bus, 0)
    assert call('trial_start') == 1
    assert call('trial_page') == (7 if fault else 0)
    assert word(base+0x5010) == int(not fault)
    assert cpu.mem_read(buf, 2048) == (bytes(2048) if fault else payload)
    assert not word(spi+0x18) and not word(dma+0x100)
    call('trial_stop')
    assert (word(bus), word(mbus), word(access)) == (0, 4, 0x38bc7800)


for case in (None, 'fifo', 'timeout', 'error', 'short'):
    run(case)
print('SPI DMA completion, fault and cleanup tests passed')
