# SPDX-License-Identifier: GPL-2.0-only
"""Check the real ARM SPI NAND command bytes across the 128 MiB boundary."""
from pathlib import Path
import subprocess
import sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_LR, UC_ARM_REG_SP)

out = Path(sys.argv[1])
symbols = {name: int(addr, 16) for addr, _, name in
           (line.split() for line in subprocess.check_output(
               [sys.argv[2], '--defined-only', out / 'audit.elf'], text=True).splitlines())}
cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
cpu.mem_map(0x44030000, 16384)
cpu.mem_write(0x44030000, (out / 'audit.bin').read_bytes())
cpu.mem_map(0x44100000, 4096)
sent = []


def transfer(cpu, addr, size, data):
    tx, n, rx, length = [cpu.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1,
                                                    UC_ARM_REG_R2, UC_ARM_REG_R3)]
    sent.append(bytes(cpu.mem_read(tx,n)))
    if length:
        cpu.mem_write(rx,bytes(length))
    cpu.reg_write(UC_ARM_REG_R0,1)
    cpu.reg_write(UC_ARM_REG_R1,0)
    cpu.reg_write(UC_ARM_REG_R2,0)
    cpu.reg_write(UC_ARM_REG_R3,0)
    from unicorn.arm_const import UC_ARM_REG_PC
    cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))


cpu.hook_add(UC_HOOK_CODE, transfer, None, symbols['transfer'], symbols['transfer'])
for number in (0,65535,65536,131071,131072):
    sent.clear()
    cpu.reg_write(UC_ARM_REG_SP,0x44034000)
    cpu.reg_write(UC_ARM_REG_LR,0x44034000)
    cpu.reg_write(UC_ARM_REG_R0,number)
    cpu.reg_write(UC_ARM_REG_R1,0x44100000)
    cpu.emu_start(symbols['page_read'],0x44034000,count=50000)
    if number == 131072:
        assert not sent and cpu.reg_read(UC_ARM_REG_R0) != 0
    else:
        assert cpu.reg_read(UC_ARM_REG_R0) == 0
        commands = [b'\x13'+number.to_bytes(3,'big'), b'\x0f\xc0'] + [
            b'\x03'+col.to_bytes(2,'big')+b'\0' for col in range(0,2048,64)]
        if number%64<2:
            commands = commands[:2]+[b'\x03\x08\0\0']+commands[2:3]
        assert sent == commands
print('SPI NAND row, column and bounds checks passed')
