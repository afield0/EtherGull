# SPDX-License-Identifier: GPL-2.0-only
"""Verify the actual ARM reload check before making a one-way Linux jump."""
from pathlib import Path
import struct
import subprocess
import sys
import zlib
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP)

out = Path(sys.argv[1])
symbols = {name: int(addr, 16) for addr, _, name in
           (line.split() for line in subprocess.check_output(
               [sys.argv[2], '--defined-only', out/'fast-boot.elf'], text=True).splitlines())}
base = 0x440c0000
assert symbols['fel_entry'] == base
tree = struct.pack('>II', 0xd00dfeed, 64) + bytes(56)
kernel = bytes(44) + struct.pack('<I', 8192) + bytes(8192-48)
expected = [len(tree), zlib.crc32(tree), len(kernel), zlib.crc32(kernel)]


def run(route, sizes):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(base, 0x9000)
    cpu.mem_write(base, (out/'fast-boot.bin').read_bytes())
    cpu.mem_write(base+0x4000, struct.pack('<4I', *sizes))
    cpu.mem_write(base+0x5000, tree)
    cpu.mem_write(base+0x6000, kernel)
    for reg, value in [(UC_ARM_REG_R0, route), (UC_ARM_REG_R1, base+0x4000),
                       (UC_ARM_REG_R2, base+0x5000), (UC_ARM_REG_R3, base+0x6000),
                       (UC_ARM_REG_LR, base), (UC_ARM_REG_SP, base+0x4000)]:
        cpu.reg_write(reg, value)
    cpu.emu_start(symbols['verify_reload'], base, count=500000)
    assert cpu.reg_read(UC_ARM_REG_PC) == base
    return cpu.reg_read(UC_ARM_REG_R0)


assert run(2, expected)
assert not run(1, expected) and not run(0, expected)
for i in range(4):
    wrong = expected.copy()
    wrong[i] ^= 1
    assert not run(2, wrong)
print('ARM reload route, length and CRC checks passed')
