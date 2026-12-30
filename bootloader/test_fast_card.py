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
splash = sys.argv[3:] == ['splash']
lab = splash or sys.argv[3:] == ['lab']
trial = lab or sys.argv[3:] == ['sd-trial']
loader = 'ddr-card' if lab else 'fel-card' if trial else 'fast-card'
selector = 'card-media' if trial else loader
symbols = {name: int(addr, 16) for addr, _, name in
           (line.split() for line in subprocess.check_output(
               [sys.argv[2], '--defined-only', out/(selector+'.elf')], text=True).splitlines())}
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
    assert code == (out/(loader+'.bin')).read_bytes()
    cpu.mem_write(0x40000, code)

    if trial and not lab:
        cpu.mem_map(0,4096)
        for request in (0, 0x5a, 0):
            cpu.mem_write(0x07090118, struct.pack('<I', request))
            cpu.emu_start(0x40000, 0x20, count=100)
            assert cpu.reg_read(UC_ARM_REG_PC) == 0x20
            assert not any(cpu.mem_read(0x07090118,4))
    if trial:
        media = (out/'card-media.bin').read_bytes()
        assert media in (out/'ddr-card.bin').read_bytes()
        cpu.mem_map(0x440b0000,0x4000)
        cpu.mem_write(0x440b0000,media)

    transfers = []

    def device(cpu, addr, size, name):
        value = 0
        if name == 'sectors':
            sector, dest, count = [cpu.reg_read(r) for r in
                                   (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)]
            assert 1 <= count <= 128
            if tmp <= dest < tmp+0xb00000:
                transfers.append(count)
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
    for reg, val in [(UC_ARM_REG_SP, 0x440b3f80 if trial else 0x50000), (UC_ARM_REG_LR, 0x40000),
                     (UC_ARM_REG_R0, tmp), (UC_ARM_REG_R1, tree), (UC_ARM_REG_R2, kernel)]:
        cpu.reg_write(reg, val)
    cpu.emu_start(symbols['select_kernel'], 0x40000, timeout=60000000)
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x40000
    assert cpu.reg_read(UC_ARM_REG_R0) == int(not damage)
    if lab:
        assert 128 in transfers, "missing contiguous 64 KiB SD read"
    if damage:
        assert not any(cpu.mem_read(tree, 40)) and not any(cpu.mem_read(kernel,48))
        return
    for addr, filename in [(tree,'linux.dtb'), (kernel,'zImage')]:
        if lab:
            folder = out.parent/'upstream' if splash else out.parent
            expected = (folder/'images/fast'/('sd.dtb' if addr==tree else 'zImage')).read_bytes()
        else:
            expected = (out.parent/'sd'/filename).read_bytes()
        assert cpu.mem_read(addr, len(expected)) == expected


img = out.parent/('ethergull-fel-sd.img' if trial else 'ethergull-fast-sd.img')
if splash:
    img = out.parent/'ethergull-splash-sd.img'
elif lab:
    img = out.parent.parent/'ethergull-lab-sd.img'
with img.open('rb') as card:
    run(card, False)
    run(card, True)
print('Fast card FAT reads, payload comparison and corruption refusal passed')
