# SPDX-License-Identifier: GPL-2.0-only
"""Check single-core MMIO isolation, preflight and completion handling."""
from pathlib import Path
import struct
import sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC

code = (Path(sys.argv[1])/'release.bin').read_bytes()
base = 0x440d0000
nonce = 0x71234365


def run(core, fault=None):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    page = 0x44200000+4096*core
    for addr in (base,base+4096,0x44000000,page,0x7050000,0x7051000,0x9010000):
        cpu.mem_map(addr,4096)

    def put(addr,val):
        cpu.mem_write(addr,struct.pack('<I',val))

    index = 4*core
    vector, request = 0x7050070+index, 0x7051080+index
    cpu.mem_write(base,code)
    put(base+0xb80,core)
    put(base+0xb84,nonce)
    put(0x44000bfc,0x45470500)
    for i in range(4):
        put(0x7051050+4*i,255 if i>=core else 0)
        put(0x7051070+4*i,0x32 if i else 0x31)
        put(0x7051080+4*i,1)
    if core>1 and fault!='disabled':
        put(0x7051100,0xaa160001)
        put(0x7051140,24)
        put(0x7051144,24)
    else:
        put(0x7051140,2)
        put(0x7051144,1 if fault!='timing' else 3)
    if fault=='foreign':
        put(0x705108c,0x10001)
    put(0x9010060+index,0x20007 if fault=='hotplug' else 0x20006)
    put(request,1)
    put(vector,int(fault=='busy'))
    put(page+0xfc0,nonce)
    put(page+0xfd4,core)
    put(page+0xfd0,int(fault=='stale'))
    setup = [(0x7051144,24),(0x7051140,24),(0x7051100,0x16aa0000),(0x7051100,0xaa160001)]
    expected = (setup if core==1 else [])+[(vector,page),(request,0x10001)]
    events = []

    def write(cpu, kind, addr, size, value, user):
        if base<=addr<base+4096:
            return
        events.append((addr,value))
        assert size==4 and events==expected[:len(events)]

    def read(cpu, kind, addr, size, value, user):
        if events==expected and fault!='timeout':
            put(request,1)
            put(page+0xfc4,0x80000000|core)
            put(page+0xfcc,0 if fault=='wrong' else nonce^0xffffffff)
            put(page+0xfd0,0x45470101)

    cpu.hook_add(UC_HOOK_MEM_WRITE,write)
    if fault!='timeout':
        cpu.hook_add(UC_HOOK_MEM_READ,read,None,request,request)
    cpu.reg_write(UC_ARM_REG_SP,0x68000)
    cpu.reg_write(UC_ARM_REG_LR,base+4096)
    cpu.emu_start(base,base+4096,count=40000000)
    assert cpu.reg_read(UC_ARM_REG_PC)==base+4096
    refusal = core not in (1,2,3) or fault in ('busy','stale','hotplug','foreign','timing','disabled')
    assert events==([] if refusal else expected)
    status = int.from_bytes(cpu.mem_read(base+0xbfc,4),'little')
    assert (status==0x45471100)==(not refusal and not fault)


for core in (0,1,2,3,4):
    run(core)
run(2,'disabled')
for fault in ('busy','stale','hotplug','timeout','wrong','timing','foreign'):
    run(1,fault)
print('CPU release preflight, address isolation, acknowledgement and timeout passed')
