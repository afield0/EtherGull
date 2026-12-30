# SPDX-License-Identifier: GPL-2.0-only
"""Run the current ARM loader against the FAT32 partition of an actual SD image.
Mock DDR training, UART, SD controller initialization and sector I/O only.
"""
from pathlib import Path
import struct
import subprocess
import sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_CPSR)
import image

out = Path(sys.argv[1])
symbols = {name: int(addr, 16) for addr, _, name in
           (line.split() for line in subprocess.check_output(
               [sys.argv[2], '--defined-only', out / 'direct.elf'], text=True).splitlines())}
kernel, tree = 0x43100000, 0x43000000


def run(disk, bad):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(0x07090000,4096)
    cpu.mem_map(0x40000, 65536)
    cpu.mem_map(tree, 0xc00000)
    disk.seek(8192)
    image.verify(disk.read(65536))
    # The saved card may predate a rebuild. Match the code to the ELF hooks.
    rom = (out / 'direct.bin').read_bytes()
    image.verify(rom)
    cpu.mem_write(0x40000, rom)
    cpu.reg_write(UC_ARM_REG_CPSR, 0x1f)

    def emulate(cpu, addr, size, name):
        if name == 'stopped':
            cpu.emu_stop()
            return
        result = 0
        if name == 'stage1':
            cpu.mem_write(symbols['stage_status'], struct.pack('<I', 0x45470400))
        elif name == 'sector':
            block = cpu.reg_read(UC_ARM_REG_R0)
            disk.seek(block*512)
            payload = disk.read(512)
            assert len(payload) == 512
            if bad and block == 32768:
                payload = payload[:13]+b'\0'+payload[14:]
            cpu.mem_write(cpu.reg_read(UC_ARM_REG_R1), payload)
            result = 1
        cpu.reg_write(UC_ARM_REG_R0, result)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    for name in ('stage1', 'init', 'sector', 'uart_puts', 'stopped'):
        cpu.hook_add(UC_HOOK_CODE, emulate, name, symbols[name], symbols[name])
    cpu.emu_start(0x40000, kernel, count=6000000)
    if bad:
        assert cpu.reg_read(UC_ARM_REG_PC) == symbols['stopped']
        assert cpu.mem_read(symbols['stage_status'], 4) == struct.pack('<I', 0x4547090b)
        return
    assert cpu.reg_read(UC_ARM_REG_PC) == kernel
    for addr, filename in [(tree, 'linux.dtb'), (kernel, 'zImage')]:
        expected = (out.parent / 'sd' / filename).read_bytes()
        assert cpu.mem_read(addr, len(expected)) == expected
    assert [cpu.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)] == [0, 0xffffffff, tree]


with (out.parent / 'ethergull-sd.img').open('rb') as disk:
    run(disk, True)
    run(disk, False)
print('Direct boot simulation passed. Invalid FAT rejected, payloads and ARM entry verified.')
