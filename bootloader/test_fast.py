# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the linked SRAM reset path, PLL sequence, cache table and ARM entry."""
import struct
import subprocess
import sys
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ
from unicorn.arm_const import (UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_R0,
                               UC_ARM_REG_R1, UC_ARM_REG_R2, UC_CPU_ARM_CORTEX_A7)
import image

out=Path(sys.argv[1])
sd_only = sys.argv[3:] == ['sd-trial']
relocated = sd_only or sys.argv[3:] == ['ddr-selector']
def read_symbols(name):
    lines = subprocess.check_output([sys.argv[2], '--defined-only', out/(name+'.elf')],
                                    text=True).splitlines()
    return {name:int(addr,16) for addr,kind,name in (line.split() for line in lines)
            if kind.isupper()}

name = 'ddr-card' if sd_only else 'ddr-selector' if relocated else 'fast'
symbols = read_symbols(name)
if relocated:
    stem = 'card-media' if sd_only else 'ddr-media'
    media = read_symbols(stem)
    payload = (out/(stem+'.bin')).read_bytes()
    assert media['fel_entry']==0x440b0000 and media['stage_status']==0x440b2ffc
    assert media['stack_top']==0x440b4000
    assert 0<len(payload)<=0x2ff8
rom=(out/(name+'.bin')).read_bytes()
image.verify(rom)


def run(source, bad_pin=False, busy=False, rom_spi=False, damage=False):
    cpu=Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A7)
    cpu.mem_map(0x07090000,4096)
    cpu.mem_map(0x40000,65536)
    cpu.mem_write(0x40000,rom)
    for addr in (0x02002000,0x03604000,0x08140000,0x440b4000,0x43100000):
        cpu.mem_map(addr,4096)
    cpu.mem_map(0x44100000,16384)
    if relocated:
        cpu.mem_map(0x440b0000,16384)
        if damage:
            def corrupt(cpu,kind,addr,size,val,data):
                cpu.mem_write(0x440b0000,b'BAD!')
            cpu.hook_add(UC_HOOK_MEM_READ,corrupt,None,0x440b0000,0x440b0000)
    def put(addr,val):
        cpu.mem_write(addr,struct.pack('<I',val))
    def get(addr):
        return int.from_bytes(cpu.mem_read(addr,4),'little')
    pll=0x02002340
    put(pll,0xb8001400)
    put(0x08140018,3<<24)
    put(0x08140020,13)
    put(0x03604104,int(bad_pin)<<20)
    put(0x02002f04,int(busy))
    if rom_spi:
        cpu.mem_map(0x04025000,4096)
        put(0x02002f04,0x10001)
        put(0x02002f00,0x80000005)
        put(0x04025008,int(busy)<<31)
    rates=[]
    def lock(cpu,kind,addr,size,val,data):
        if get(pll)&(1<<26):
            assert not get(0x08140018)
            rates.append((get(pll)>>8)&255)
            put(pll,(get(pll)&~(1<<26))|(1<<28))
    def stub(cpu,addr,size,name):
        if name=='stopped':
            cpu.emu_stop()
            return
        if name=='stage1':
            put(symbols['stage_status'],0x45470400)
        if name=='cache_run':
            assert rates==[30,42] and not busy and not damage
            if relocated:
                assert cpu.mem_read(0x440b0000,len(payload))==payload
                assert 0x440b3000<=cpu.reg_read(UC_ARM_REG_SP)<0x440b4000
            assert get(0x44100000)==0x1402
            assert get(0x44100000+4*0x40)==0x04010416
            assert get(0x44100000+4*0x441)==0x44101412
            assert get(0x44100000+4*0x431)==0x4311140e
            put(0x440b4004,source)
        cpu.reg_write(UC_ARM_REG_R0,0)
        cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))
    cpu.hook_add(UC_HOOK_MEM_READ,lock,None,pll,pll)
    if relocated:
        for key in ('cache_run','uart_puts'):
            cpu.hook_add(UC_HOOK_CODE,stub,key,media[key],media[key])
    for name in ('stage1','cache_run','uart_puts','stopped'):
        if relocated and name=='cache_run':
            continue
        cpu.hook_add(UC_HOOK_CODE,stub,name,symbols[name],symbols[name])
    cpu.emu_start(0x40000,0x43100000,count=400000)
    assert rates==([] if bad_pin else [30,42])
    if bad_pin or busy or source not in (1,2) or damage or (sd_only and source!=1):
        assert cpu.reg_read(UC_ARM_REG_PC)==symbols['stopped']
    else:
        if relocated:
            assert cpu.reg_read(UC_ARM_REG_SP)==symbols['stack_top']
        assert cpu.reg_read(UC_ARM_REG_PC)==0x43100000
        assert [cpu.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2)]==[0,0xffffffff,0x43000000]


for route in (0,1,2):
    run(route)
run(1,bad_pin=True)
run(2,busy=True)
run(2,rom_spi=True)
run(2,rom_spi=True,busy=True)
print('Fast SRAM clock guards, cache table and Linux handoff passed')

if relocated:
    run(1 if sd_only else 2, damage=True)
    run(3)
    print('DDR selector copy, stack switch, corruption and invalid route checks passed')


def recovery(linux, vendor, stuck=False):
    # Execute only reset through the ROM boundary or the first DDR instruction.
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A7)
    cpu.mem_map(0,4096)
    cpu.mem_map(0x40000,65536)
    cpu.mem_write(0x40000,rom)
    cpu.mem_map(0x07090000,4096)
    rtc = 0x07090100
    words = [11,22,vendor,44,55,66,linux,88]
    cpu.mem_write(rtc,struct.pack('<8I',*words))
    if stuck:
        def stick(cpu,kind,addr,size,val,user):
            cpu.mem_write(addr,struct.pack('<I',linux))
        cpu.hook_add(UC_HOOK_MEM_READ,stick,None,rtc+24,rtc+24)
    def stop(cpu,addr,size,user):
        cpu.emu_stop()
    cpu.hook_add(UC_HOOK_CODE,stop,None,symbols['stage1'],symbols['stage1'])
    for attempt in range(2):
        # Include the SRAM page buffer in the reset-time BSS clear.
        cpu.emu_start(0x40000,0x20,count=100+3*((symbols["bss_end"]-symbols["bss_start"])//4))
        requested = linux==0x5a or vendor==0x5aa5a55a
        target = 0x20 if requested and not (stuck or attempt) else symbols['stage1']
        assert cpu.reg_read(UC_ARM_REG_PC)==target
        if linux==0x5a and not stuck:
            words[6]=0
        if vendor==0x5aa5a55a:
            words[2]=0
        assert cpu.mem_read(rtc,32)==struct.pack('<8I',*words)


for request in ((0x5a,0),(0,0x5aa5a55a),(0x5a,0x5aa5a55a),(0x59,0x1234),
                (0x15a,0x5aa5a55b),(0x5a,123),(0x5a,0,True)):
    recovery(*request)
print('One-shot FEL, unrelated RTC flags, failed clear and second reset passed')
