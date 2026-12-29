# SPDX-License-Identifier: GPL-2.0-only
"""Check the real FEL helper's ARM section descriptors before enabling the MMU."""
from pathlib import Path
import struct
import subprocess
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP,
                               UC_CPU_ARM_CORTEX_A7)

out = Path(sys.argv[1])
symbols = {name: int(addr, 16) for addr, _, name in
           (line.split() for line in subprocess.check_output(
               [sys.argv[2], '--defined-only', out/'performance.elf'], text=True).splitlines())}
entry = 0x44080000
assert symbols['stage_status'] == entry+0x2ffc
code = (out/'performance.bin').read_bytes()
assert len(code) <= 0x2ff8


def run(request, initialized):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A7)
    for base in (0x44000000, 0x03130000, 0x02002000):
        cpu.mem_map(base, 4096)
    cpu.mem_map(entry, 0x5000)
    cpu.mem_map(0x44100000, 16384)
    cpu.mem_write(0x44100000, bytes([255])*16384)
    cpu.mem_write(entry, code)
    cpu.mem_write(entry+0x2ff8, struct.pack('<I',request))
    if initialized:
        cpu.mem_write(0x44000bfc, struct.pack('<I',0x45470500))
    cpu.reg_write(UC_ARM_REG_SP,0x68000)
    cpu.reg_write(UC_ARM_REG_LR,entry+0x5000)
    end = symbols['cache_run'] if initialized and request<=5 else entry+0x5000
    cpu.emu_start(entry,end,count=200000)
    if not initialized or request>5:
        assert cpu.reg_read(UC_ARM_REG_PC)==entry+0x5000
        assert cpu.mem_read(0x44100000,16384)==bytes([255])*16384
        return
    assert cpu.reg_read(UC_ARM_REG_PC)==symbols['cache_run']
    table = struct.unpack('<4096I',cpu.mem_read(0x44100000,16384))
    for index, descriptor in enumerate(table):
        if index in (0x20,0x26,0x36,0x40):
            assert descriptor == (index<<20) | 0x10416
        elif 0x400 <= index < 0x480:
            attr = 0x1412 if index==0x441 else 0x1140e
            assert descriptor == (index<<20) | attr
        else:
            assert descriptor == 0


for request in (1,3,5,7):
    run(request, True)
run(1, False)
print('FEL cache mappings and request guards passed')
