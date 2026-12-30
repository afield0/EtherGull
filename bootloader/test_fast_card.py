# SPDX-License-Identifier: GPL-2.0-only
"""Execute the linked SD-only ARM selector against the byte-exact FAT image."""
from pathlib import Path
import struct
import subprocess
import sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)
import image

out = Path(sys.argv[1])
symbols = {name: int(addr, 16) for addr, _, name in
           (line.split() for line in subprocess.check_output(
               [sys.argv[2], '--defined-only', out/'fast-card.elf'], text=True).splitlines())}
assert 'nand_bundle' not in symbols
tmp, tree, kernel = 0x41000000, 0x43000000, 0x43100000


def run(card, damage):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(0x07090000,4096)
    cpu.mem_map(0x40000, 65536)
    cpu.mem_map(tmp, 0xb00000)
    cpu.mem_map(tree, 0xc00000)
    card.seek(8192)
    code = card.read(65536)
    image.verify(code)
    assert code == (out/'fast-card.bin').read_bytes()
    cpu.mem_write(0x40000, code)

    def device(cpu, addr, size, name):
        value = 0
        if name == 'sectors':
            sector, dest, count = [cpu.reg_read(r) for r in
                                   (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)]
            card.seek(sector*512)
            data = card.read(count*512)
            assert len(data) == count*512
            if damage and dest == tmp:
                assert data[:4] == b'EG01'
                data = data[:24]+bytes([data[24]^1])+data[25:]
            cpu.mem_write(dest, data)
            value = 1
        cpu.reg_write(UC_ARM_REG_R0, value)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    for name in ('init', 'sectors', 'uart_puts'):
        cpu.hook_add(UC_HOOK_CODE, device, name, symbols[name], symbols[name])
    for reg, val in [(UC_ARM_REG_SP, 0x50000), (UC_ARM_REG_LR, 0x40000),
                     (UC_ARM_REG_R0, tmp), (UC_ARM_REG_R1, tree), (UC_ARM_REG_R2, kernel)]:
        cpu.reg_write(reg, val)
    cpu.emu_start(symbols['select_kernel'], 0x40000, timeout=60000000)
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x40000
    assert cpu.reg_read(UC_ARM_REG_R0) == int(not damage)
    if damage:
        assert not any(cpu.mem_read(tree, 40)) and not any(cpu.mem_read(kernel,48))
        return
    for addr, filename in [(tree,'linux.dtb'), (kernel,'zImage')]:
        expected = (out.parent/'sd'/filename).read_bytes()
        assert cpu.mem_read(addr, len(expected)) == expected


with (out.parent/'ethergull-fast-sd.img').open('rb') as card:
    run(card, False)
    run(card, True)
print('Fast card FAT reads, payload comparison and corruption refusal passed')
