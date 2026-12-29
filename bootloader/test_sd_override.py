# SPDX-License-Identifier: GPL-2.0-only
"""Run the combined ARM FAT reader on a fragmented synthetic FAT32 card."""
from pathlib import Path
import struct
import subprocess
import sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_SP, UC_ARM_REG_PC, UC_ARM_REG_LR)

out = Path(sys.argv[1])
symbols = {name: int(addr, 16) for addr, _, name in
           (line.split() for line in subprocess.check_output(
               [sys.argv[2], '--defined-only', out / 'select.elf'], text=True).splitlines())}
base, dest = 0x44010000, 0x41000000
card = {i: bytearray(512) for i in (0, 1, 2, 514)}
for i in (0, 1):
    card[i][510:] = b'\x55\xaa'
card[0][450] = 12
struct.pack_into('<II', card[0], 454, 1, 262614)
struct.pack_into('<HBHB', card[1], 11, 512, 4, 1, 1)
struct.pack_into('<III', card[1], 32, 262614, 512, 0)
struct.pack_into('<I', card[1], 44, 2)
card[514][:11] = b'EGDEV   BIN'
payload = bytes(range(251))*13
struct.pack_into('<HI', card[514], 26, 7, len(payload))
for cluster, link in ((7, 3), (3, 0xfffffff)):
    struct.pack_into('<I', card[2], cluster*4, link)
for i, block in enumerate((534, 535, 536, 537, 518, 519, 520)):
    card[block] = payload[i*512:i*512+512].ljust(512, b'\0')


def run(fail):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(base, 16384)
    cpu.mem_write(base, (out/'select.bin').read_bytes())
    cpu.mem_map(dest, 4096)
    modes, reads = [], []

    def emulate(cpu, addr, size, name):
        result = 0
        if name == 'init':
            modes.append(cpu.reg_read(UC_ARM_REG_R0))
        if name == 'sectors':
            lba, target, count = [cpu.reg_read(r) for r in
                                  (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)]
            if target < dest+4096:
                reads.append((lba, count))
            if not (fail and lba == 518 and count > 1):
                cpu.mem_write(target, b''.join(card[lba+i] for i in range(count)))
                result = 1
        cpu.reg_write(UC_ARM_REG_R0, result)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    for name in ('init', 'sectors', 'uart_puts'):
        cpu.hook_add(UC_HOOK_CODE, emulate, name, symbols[name], symbols[name])
    cpu.reg_write(UC_ARM_REG_SP, base+16384)
    cpu.reg_write(UC_ARM_REG_LR, base)
    cpu.reg_write(UC_ARM_REG_R0, dest)
    cpu.emu_start(symbols['sd_override'], base, count=50000)
    assert cpu.reg_read(UC_ARM_REG_R0) == len(payload)
    assert cpu.mem_read(dest, len(payload)) == payload
    assert modes == ([1, 0] if fail else [1])
    assert reads[:2] == [(534, 4), (518, 3)]
    assert len(reads) == (9 if fail else 2)
    assert all(count == 1 for _, count in reads[2:])


run(False)
run(True)
print('Combined SD fragmented reads, partial cluster and one-bit retry passed')
