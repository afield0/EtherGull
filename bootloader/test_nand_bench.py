# SPDX-License-Identifier: GPL-2.0-only
"""Run the ARM SPI driver against a FIFO model. Reject any unexpected command."""
from pathlib import Path
import struct
import subprocess
import sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP, UC_ARM_REG_PC, UC_ARM_REG_LR

out = Path(sys.argv[1])
symbols = {name: int(addr, 16) for addr, _, name in
           (line.split() for line in subprocess.check_output(
               [sys.argv[2], '--defined-only', out/'nand-bench.elf'], text=True).splitlines())}
base, spi, clk, bus, buf = 0x44010000, 0x04025000, 0x02002f00, 0x02002f04, 0x41000000


def run(mode, protected=False):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for addr in (spi, clk & ~4095, 0x03604000, buf):
        cpu.mem_map(addr, 4096)
    cpu.mem_map(base, 16384)
    cpu.mem_write(base, (out/'nand-bench.bin').read_bytes())
    tx, rx, reads = bytearray(), bytearray(), []

    def word(addr):
        return int.from_bytes(cpu.mem_read(addr, 4), 'little')

    def put(addr, val):
        cpu.mem_write(addr, struct.pack('<I', val))

    def write(cpu, access, addr, size, val, user):
        if addr == spi+0x200:
            tx.append(val)
        if addr != spi+8 or not val >> 31:
            return
        assert word(clk) == 0x80000000 | (mode & 1)
        assert not rx and word(spi+0x34) == len(tx)
        count = word(spi+0x30)-len(tx)
        quad = tx[0] == 0x6b
        assert word(spi+0x38) == len(tx) | (quad << 29)
        if tx == b'\x9f\0':
            rx.extend(bytes.fromhex('efaa22ffff'))
        elif tx[0] == 15:
            rx.append({0xa0: 2 if protected else 0, 0xb0: 24, 0xc0: 0}[tx[1]])
        elif tx[0] == 0x13:
            assert tx == bytes.fromhex('13010002')
        else:
            assert tx[0] == (0x6b if mode & 2 else 3)
            assert tx[3] == 0 and count == 64
            reads.append(int.from_bytes(tx[1:3], 'big'))
            rx.extend(range(64))
        assert count == len(rx)
        put(spi+0x1c, count)
        tx.clear()

    def read(cpu, access, addr, size, val, user):
        if addr in (spi+4, spi+8):
            put(addr, word(addr) & 0x7fffffff)
        if addr == spi+0x300:
            assert len(rx) >= size
            cpu.mem_write(addr, bytes(rx[:size]))
            del rx[:size]

    def sample(cpu, addr, size, user):
        cpu.reg_write(UC_ARM_REG_R0, 65538)
        cpu.reg_write(UC_ARM_REG_R1, buf)
        cpu.reg_write(UC_ARM_REG_PC, symbols['page_read'])

    cpu.hook_add(UC_HOOK_MEM_WRITE, write, None, spi, spi+4095)
    cpu.hook_add(UC_HOOK_MEM_READ, read, None, spi, spi+4095)
    cpu.hook_add(UC_HOOK_CODE, sample, None, symbols['read_ubi'], symbols['read_ubi'])
    put(base+0x2ff8, mode)
    cpu.reg_write(UC_ARM_REG_SP, base+16384)
    cpu.reg_write(UC_ARM_REG_LR, base)
    cpu.reg_write(UC_ARM_REG_R0, buf)
    cpu.emu_start(symbols['nand_bundle'], base, count=100000)
    assert cpu.reg_read(UC_ARM_REG_PC) == base
    assert not word(clk) and not word(bus) and not rx and not tx
    if protected or mode > 3:
        assert not reads
    else:
        assert reads == list(range(0, 2048, 64))
        assert cpu.mem_read(buf, 2048) == bytes(range(64))*32


for mode in range(5):
    run(mode)
run(2, True)
print('NAND clock, lane selection, FIFO data, WP-E refusal and restore checks passed')
