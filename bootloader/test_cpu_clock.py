# SPDX-License-Identifier: GPL-2.0-only
"""Run the FEL helper with simulated PLL lock and rollback failures."""
from pathlib import Path
import sys
import struct
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_PC

entry, pll, source, div = 0x44030000, 0x02002340, 0x08140018, 0x08140020
code = Path(sys.argv[1]).read_bytes()


def run(mhz, failures=0, divider=13, pin=0, initial=20, speed=0x26):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for addr in (0x44000000, 0x02002000, 0x08140000, 0x03604000, 0x03006000):
        cpu.mem_map(addr, 4096)
    cpu.mem_map(entry, 16384)
    cpu.mem_write(entry, code)

    def put(addr, value):
        cpu.mem_write(addr, struct.pack('<I', value))

    def get(addr):
        return int.from_bytes(cpu.mem_read(addr, 4), 'little')

    put(0x03006220,speed<<16)
    old = 0xb8000000 | initial << 8
    put(0x44000bfc, 0x45470500)
    put(entry+0x3bf8, mhz)
    put(pll, old)
    put(source, 3 << 24)
    put(div, divider)
    put(0x03604104, pin << 20)
    updates = []

    def write(cpu, access, addr, size, value, user):
        if entry+0x3bd0 <= addr < entry+16384:
            return
        assert addr in (source, pll)
        if addr == pll:
            assert get(source) == 0
            if value & (1 << 26):
                updates.append(value)
        elif value:
            assert value == 3 << 24 and get(pll) & (1 << 28)

    def lock(cpu, access, addr, size, value, user):
        if get(pll) & (1 << 26) and len(updates) > failures:
            put(pll, (get(pll) & ~(1 << 26)) | (1 << 28))

    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_MEM_READ, lock, None, pll, pll)
    cpu.reg_write(UC_ARM_REG_SP, entry+16384)
    cpu.reg_write(UC_ARM_REG_LR, entry+16384)
    cpu.emu_start(entry, entry+16384, count=600000)
    assert cpu.reg_read(UC_ARM_REG_PC) == entry+16384
    status = get(entry+0x3bfc)-0x45470d00
    if divider != 13 or pin not in (0, 15) or mhz not in (480, 720, 1008, 1200) or (mhz==1200 and speed!=0x26):
        assert status == 1 and not updates and get(pll) == old
    elif failures == 2:
        assert status == 3 and get(source) == 0
        return
    elif failures:
        assert status == 4 and get(pll) == old
    else:
        assert status == 0 and get(pll) == 0xb8000000 | (mhz//24)<<8
    assert get(source) == 3 << 24


for freq in (480, 720, 1008, 1200):
    run(freq)
run(1200, speed=0x22)
run(1200, failures=1, initial=42)
run(1224)
run(480, initial=42)
run(1008, divider=0)
run(1008, pin=5)
run(1008, pin=15)
run(1008, failures=1)
run(1008, failures=2)
print('CPU PLL handoff, refusal, rollback and oscillator fallback passed')
