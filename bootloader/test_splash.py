# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the linked ARM ownership protocol with a simulated RV mailbox."""
from pathlib import Path
import struct
import subprocess
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_R0
from fel_reset import splash_result
from install import nand_reference
from lab_cycle import capture

out = Path(sys.argv[1])
lab_nand = sys.argv[3:] == ['nand-lab']
nand = lab_nand or sys.argv[3:] == ['nand']
stem = 'ddr-selector' if nand else 'ddr-card'
sym = {name:int(addr,16) for addr,kind,name in
       (s.split() for s in subprocess.check_output([sys.argv[2],out/(stem+'.elf')],
                                                  text=True).splitlines()) if kind=='T'}
def pixels(folder, compact):
    data=iter((folder/'splash.rle').read_bytes())
    frame=bytearray()
    for b in data:
        count=(b&63)+1
        if compact and count==64:
            count*=next(data)
        frame.extend([b>>6]*count)
    return frame
frame=pixels(out,nand)
assert len(frame)==240*320
if nand:
    assert frame==pixels(out.parent/'splash',False)
if lab_nand:
    lab = out.parent/'upstream/images/fast'
    dt = (lab/'nand.dtb').read_bytes()
else:
    dt = (out/'nand.dtb' if nand else out.parent/'upstream/images/fast/sd.dtb').read_bytes()
assert dt.count(b' ethergull_splash=0 ')==1
rv = (out/'rv.bin').read_bytes()
for case in ('ok','busy','stalled','partial','backlight-off','invalid-sd','old-tree'):
    cpu = Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base in (0x40000,0x01a00000,0x02002000,0x03604000,0x04026000,0x42000000,0x43000000):
        cpu.mem_map(base,0x40000 if base==0x43000000 else 65536)
    cpu.mem_write(0x40000,(out/(stem+'.bin')).read_bytes())
    cpu.mem_write(sym['uart_puts'],bytes.fromhex('7047' if nand else '1eff2fe1')) # bx lr
    def put(a,v):
        cpu.mem_write(a,struct.pack('<I',v))
    def get(a):
        return int.from_bytes(cpu.mem_read(a,4),'little')
    def call(name,arg):
        cpu.reg_write(UC_ARM_REG_SP,0x50000)
        cpu.reg_write(UC_ARM_REG_LR,0x40000)
        cpu.reg_write(UC_ARM_REG_R0,arg)
        cpu.emu_start(sym[name]+int(nand),0x40000,count=3000000)
        assert cpu.reg_read(UC_ARM_REG_PC)==0x40000
        return cpu.reg_read(UC_ARM_REG_R0)
    if case=='busy':
        put(0x02002b94,0x30000)
        assert call('splash_start',0)==0 and get(0x02002b94)==0x30000
        continue
    assert call('splash_start',0)==1
    assert get(0x02002b94)==0x30000 and get(0x01a00204)==0x42000000
    assert cpu.mem_read(0x42000000,len(rv))==rv
    tree = dt.replace(b'splash',b'absent') if case=='old-tree' else dt
    cpu.mem_write(0x43000000,tree)
    put(0x42008000,{'stalled':0,'partial':4}.get(case,0x45474f4b))
    put(0x03604210,0 if case=='backlight-off' else 1<<16)
    call('splash_stop',int(case!='invalid-sd'))
    for addr in (0x02002b94,0x02002b80,0x02002b88,0x02002b9c,0x02002f08,0x02002f0c):
        assert get(addr)==0
    expected = tree.replace(b'splash=0',b'splash=1') if case=='ok' else tree
    assert cpu.mem_read(0x43000000,len(tree))==expected
    if case!='ok':
        assert get(0x03604218)==1<<16

cap=capture()
cap.times.update(start=0,rv=.4,handoff=1.7)
cap.data=b'E907 fallback 00000000'
assert splash_result(cap,'fallback')['splash']=='fallback'
cap.data=b'E907 frame cycles 2ba62364'
try:
    splash_result(cap,'frame')
except RuntimeError:
    pass
else:
    raise AssertionError('accepted missing Linux takeover')
cap.data+=b'EtherGull splash takeover at 0.42s'
assert 1.6<splash_result(cap,'frame')['estimated_backlight_s']<1.7
print('E907 ownership, frame size, cleanup, failed handoff and serial markers passed')

if nand:
    payload=(lab/'nand-candidate.bin' if lab_nand else out/'boot.eg01').read_bytes()
    assert nand_reference(payload,b'')==(dt,((lab if lab_nand else out)/'zImage').read_bytes())
    for bad in (payload[:-1],payload[:8]+b'\x01'+payload[9:],payload[:12]):
        try:
            nand_reference(bad,b'')
        except RuntimeError:
            continue
        raise AssertionError('accepted invalid EG01')
    cap.route='nand'
    cap.data=cap.data.replace(b'2ba62364',b'1f253d15')
    assert splash_result(cap,'frame')['splash']=='frame'
