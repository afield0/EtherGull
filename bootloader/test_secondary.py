# SPDX-License-Identifier: GPL-2.0-only
"""Inject MPIDR and SCTLR after their reads, then run the ARM acknowledgement."""
from pathlib import Path
import struct
import subprocess
import sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_PC

out = Path(sys.argv[1])
symbols = {name: int(addr, 16) for addr, _, name in
           (line.split() for line in subprocess.check_output(
               [sys.argv[2], '--defined-only', out/'secondary.elf'], text=True).splitlines())}


def run(base, mpidr, sctlr=0, nonce=0x12345678, previous=0, target=1):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(base, 4096)
    cpu.mem_write(base, (out/'secondary.bin').read_bytes())
    box = base+0xfc0
    initial = struct.pack('<5I', nonce, 0, 0, 0, previous)
    cpu.mem_write(box, initial+struct.pack("<I",target))
    writes = []

    def inject(cpu, addr, size, user):
        cpu.reg_write(UC_ARM_REG_R0, mpidr)
        cpu.reg_write(UC_ARM_REG_R1, sctlr)

    def record(cpu, kind, addr, size, value, user):
        writes.append((addr-box, size))

    hook = base+symbols['identify']
    cpu.hook_add(UC_HOOK_CODE, inject, None, hook, hook)
    cpu.hook_add(UC_HOOK_MEM_WRITE, record)
    cpu.emu_start(base, base+symbols['parked'], count=64)
    assert cpu.reg_read(UC_ARM_REG_PC) == base+symbols['parked']
    if (mpidr & 0xffffff)==target and 1<=target<=3 and not sctlr&5 and nonce and not previous:
        assert writes == [(4,4), (8,4), (12,4), (16,4)]
        assert struct.unpack('<5I', cpu.mem_read(box, 20)) == (
            nonce, mpidr, sctlr, nonce^0xffffffff, 0x45470101)
    else:
        assert not writes and cpu.mem_read(box, 20) == initial


for base in (0x440d0000, 0x44200000):
    for cpu_id in (0, 1, 2, 3, 0x101):
        run(base, 0x80000000 | cpu_id)
    for target in (0,2,3,4):
        run(base,0x80000000 | target,target=target)
    for ctl in (1, 4, 0xc51878):
        run(base, 0x80000001, ctl)
    run(base, 1, nonce=0)
    run(base, 1, previous=1)
print('Secondary probe core, cache, challenge and completion order checks passed')

# Snapshot runs on CPU0, without DDR. Only the SRAM page may be modified.
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_SP
cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
for page in (0x4b000, 0x4c000, 0x07050000, 0x09010000):
    cpu.mem_map(page, 4096)
cpu.mem_write(0x4b000, (out/'cpu-snapshot.bin').read_bytes())
addresses = [0x07050070+i*4 for i in range(4)] + [0x09010060+i*4 for i in range(4)]
addresses += [0x090100c8, 0x090100f8, 0x090100fc]
for address in addresses:
    cpu.mem_write(address, struct.pack('<I', address))


def guard(cpu, kind, addr, size, value, user):
    assert 0x4b000 <= addr <= 0x4c000-size


cpu.hook_add(UC_HOOK_MEM_WRITE, guard)
cpu.reg_write(UC_ARM_REG_SP, 0x68000)
cpu.reg_write(UC_ARM_REG_LR, 0x4c000)
cpu.emu_start(0x4b000, 0x4c000, count=1000)
assert cpu.reg_read(UC_ARM_REG_PC) == 0x4c000
assert cpu.reg_read(UC_ARM_REG_SP) == 0x68000
assert list(struct.unpack('<11I', cpu.mem_read(0x4bb84, 44))) == addresses
assert cpu.mem_read(0x4bbfc, 4) == struct.pack('<I', 0x45471000)
print('CPU0 snapshot MMIO reads, SRAM write bounds and FEL return passed')
