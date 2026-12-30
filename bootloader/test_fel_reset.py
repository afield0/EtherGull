# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn.arm_const import UC_ARM_REG_PC, UC_CPU_ARM_CORTEX_A7
from fel_reset import BASE, binary, stage

out = Path(sys.argv[1])
sd = sys.argv[2:] == ['sd-trial']
code = binary(out, sd)
cpu = Uc(UC_ARCH_ARM,UC_MODE_ARM)
cpu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A7)
cpu.mem_map(0x40000,0x10000)
cpu.mem_map(0x02003000,4096)
cpu.mem_write(0x02003304,b'\xff'*4)
cpu.mem_write(BASE,code)
cpu.emu_start(BASE,0x40b00,count=20000)
assert cpu.reg_read(UC_ARM_REG_PC)==0x40b00
assert cpu.mem_read(0x02003304,4)==b'\xff\xff\xff\xfe'
body = (out/('ddr-card.raw' if sd else 'ddr-selector.raw')).read_bytes()[0xb00:]
assert cpu.mem_read(0x40b00,len(body))==body
print('FEL reset copied the linked SRAM body and reached the production reset address')

def simulate(fault):
    ram = bytearray(16384)
    def command(op,*args):
        if op=='version':
            return b'AWUSBFEX soc=1922 scratchpad=00068000'
        addr = int(args[0],16)
        if op=='write':
            data = Path(args[1]).read_bytes()
            assert BASE<=addr<=BASE+len(ram)-len(data)
            ram[addr-BASE:addr-BASE+len(data)] = data
            if fault=='damage':
                ram[0] ^= 1
            return
        assert op=='read'
        n = int(args[1],16)
        data = {0x07050074:bytes(12),0x07051054:b'\xff\0\0\0'*3,
                0x02002c0c:(65537 if fault=='live' else 1).to_bytes(4,'little')}
        Path(args[2]).write_bytes(data.get(addr,ram[addr-BASE:addr-BASE+n]))
    try:
        stage(command,code)
    except RuntimeError as exc:
        assert fault and fault in ('damage','live'), exc
        if fault=='live':
            assert not any(ram)
        return
    assert not fault and ram[:len(code)]==code

for fault in ('live','damage',None):
    simulate(fault)
print('FEL staging verified fresh DDR guard and upload readback')

from boot_time import Capture, LINUX
from fel_reset import report

steps = b'locking\r\ncontroller\r\npads\r\ndfi\r\ntrain\r\nDDR3 trained\r\nDDR3 address test OK\r\n'
for ready, selected in [(True,True),(False,True),(True,False)]:
    cap = Capture('nand')
    cap.feed(b'DDR3 start\r\n'+steps+b'DDR3 933 MHz\r\n'+steps,1)
    if ready:
        cap.feed(b'DDR selector ready\r\n',1.2)
    cap.feed(b'Checking SD then NAND\r\nNAND mapped\r\n',1.5)
    cap.feed(b'NAND payload read\r\n',2.1)
    if selected:
        cap.feed(b'Selected NAND\r\n',2.2)
    cap.feed(b'NAND / NAND\r\n'+LINUX+b'ethergull login:',2.25)
    try:
        result = report(cap)
    except RuntimeError:
        assert not (ready and selected)
    else:
        assert ready and selected and result['payload_read_s']==0.6
        assert result['verify_unpack_handoff_s']==0.15
print('Candidate route and timing checks passed')

cap = Capture('fast-sd')
cap.feed(b'DDR3 start\r\n'+steps+b'DDR3 933 MHz\r\n'+steps,1)
cap.feed(b'DDR selector ready\r\nChecking SD\r\nSD mounted\r\n',1.2)
cap.feed(b'SD one-bit retry\r\nSD payload read\r\n',2)
cap.feed(b'Selected SD\r\nFast SD / SD\r\n'+LINUX+b'ethergull login:',2.3)
result = report(cap)
assert result['sd_retry'] and result['payload_read_s']==0.8
