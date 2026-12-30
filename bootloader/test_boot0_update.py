# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the linked FEL writer against a simulated SPI NAND transport."""
from pathlib import Path
import struct
import sys
import subprocess
import zlib
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_SP)
from boot0_update import request, BASE, BOX, EXPECTED, DESIRED, OUT, BLOCK

nm=OUT.parent/'br/host/bin/arm-linux-nm'
symbols={name:int(addr,16) for addr,kind,name in
         (line.split() for line in subprocess.check_output(
             [nm, OUT/'boot0-update.elf'],text=True).splitlines())}
entry=next(addr for name,addr in symbols.items() if name.startswith('execute.'))
code=(OUT/'boot0-update.bin').read_bytes()
if sys.argv[1:] == ['--upstream-nand']:
    target=(OUT.parent/'upstream-nand/ddr-selector.bin').read_bytes()
elif len(sys.argv)==1:
    target=(OUT/('ddr-selector.bin' if (OUT/'ddr-selector.bin').exists() else 'fast.bin')).read_bytes()
else:
    raise SystemExit('Expected only optional --upstream-nand')
old=b'X'*65536+b'\xff'*65536


def run(slot, commit=True, fault='', cold=False):
    uc=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    uc.mem_map(0x44000000,0x500000)
    uc.mem_write(BASE,code)
    uc.mem_write(0x44000bfc,struct.pack('<I',0x45470500))
    uc.mem_write(EXPECTED,old)
    uc.mem_write(DESIRED,target)
    uc.mem_write(BOX,request(slot,old,target,commit))
    if fault=='crc':
        uc.mem_write(DESIRED+100,b'x')
    flash=bytearray(old)
    if fault=='wrong': flash[0]=1
    cache=bytearray()
    commands=[]
    status=0
    lock=0x7c if cold else 0
    changes=[]
    def spi(cpu,addr,size,unused):
        nonlocal status,cache,lock
        tx,n,rx,count=[cpu.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)]
        assert n<=64 and count<=64
        packet=cpu.mem_read(tx,n)
        op=packet[0]
        data=b''
        if op==0x9f:
            data=bytes.fromhex('efaa220000')
        elif op==0x0f:
            data=bytes([{0xa0:lock|int(fault=='locked'),0xb0:24+int(cold),0xc0:status}[packet[1]]])
        elif op==0x1f:
            assert cold and commit and packet[1]==0xa0 and packet[2] in (0x48,0x7c)
            changes.append(packet[2])
            if fault!='refused': lock=packet[2]
        elif op in (0x13,0xd8,0x10):
            page=int.from_bytes(packet[1:],'big')
            assert page//64==slot
            start=(page%64)*2048
            if op==0x13:
                cache=flash[start:start+2048]+b'\xff'*128
                if fault=='marker': cache[2048]=0
                if fault=='readback' and commands: cache[0]^=1
            else:
                assert lock in (0,0x48) and status==2
                status=0
                if op==0xd8:
                    assert not commands and not start
                    flash[:]=b'\xff'*BLOCK
                    if fault=='erase': status=4
                else:
                    assert start==(len(commands)-1)*2048 and len(cache)==2048
                    flash[start:start+2048]=cache
                    if fault=='program': status=8
                commands.append(op)
        elif op==3:
            col=int.from_bytes(packet[1:3],'big')
            data=cache[col:col+count]
        elif op==6:
            assert not status
            status=2
        elif op==4:
            status &= ~2
        elif op in (2,0x84):
            assert status==2
            col=int.from_bytes(packet[1:3],'big')
            if op==2: cache=bytearray()
            assert col==len(cache) and len(packet)==35
            cache+=packet[3:]
        else:
            raise AssertionError(hex(op))
        assert len(data)==count
        if count: cpu.mem_write(rx,bytes(data))
        cpu.reg_write(UC_ARM_REG_R0,1)
        cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE,spi,None,symbols['transfer'],symbols['transfer'])
    uc.reg_write(UC_ARM_REG_SP,BASE+0x3ff8)
    uc.reg_write(UC_ARM_REG_LR,BASE+0x4000)
    uc.emu_start(entry,BASE+0x4000,count=20000000)
    assert uc.reg_read(UC_ARM_REG_PC)==BASE+0x4000
    ok=uc.reg_read(UC_ARM_REG_R0)==0
    assert ok==(slot<=1 and not fault), (fault,slot,ok)
    assert not any(uc.mem_read(BOX,4))
    if cold:
        assert lock==0x7c
        assert changes==([0x48,0x7c] if commit and fault!='wrong' else [])
    if ok and commit:
        assert commands==[0xd8]+[0x10]*32 and flash==target+b'\xff'*65536
    elif fault in ('erase','program','readback'):
        assert len(commands)==dict(erase=1,program=2,readback=33)[fault]
    else: assert not commands

for n in (1,0,2,7):
    run(n)
run(1,False)
for fault in ('crc','locked','wrong','marker','erase','program','readback'):
    run(1,True,fault)
run(1,False,cold=True)
for fault in ('','wrong','refused','program','erase','readback'):
    run(1,True,fault,cold=True)
print('ARM Boot0 dry run, slot limits, 32-page write and failure handling passed')

from redundancy import next_block
factory = b'F'*BLOCK
updated = target.ljust(BLOCK,b'\xff')
slots = [old,old]+[factory]*6
for slot in (1,0):
    assert next_block(slots,factory,updated,old)==slot
    for bad in (factory,updated[:100]+old[100:],bytes(BLOCK)):
        torn = slots.copy()
        torn[slot]=bad
        try:
            next_block(torn,factory,updated,old)
        except ValueError:
            continue
        raise AssertionError('accepted unexpected upgrade state')
    slots[slot]=updated
assert next_block(slots,factory,updated,old) is None
print('Free loader upgrade order and partial-copy refusal passed')
