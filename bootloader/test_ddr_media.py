# SPDX-License-Identifier: GPL-2.0-only
"""Run the embedded selector with simulated media and real OS payloads."""
from pathlib import Path
import subprocess
import sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_SP,
                               UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)

out, nm = map(Path, sys.argv[1:3])
upstream = sys.argv[3] == 'upstream'
pins = out.parent/'upstream/images/fast' if upstream else Path(sys.argv[3])
symbols = {name:int(addr,16) for addr,kind,name in
           (line.split() for line in subprocess.check_output(
               [nm,'--defined-only',out/'ddr-media.elf'],text=True).splitlines())
           if kind.isupper()}
entry = symbols['fel_entry']
code = (out/'ddr-media.bin').read_bytes()
rom = (out/'ddr-selector.bin').read_bytes()
assert rom.count(code)==1
if upstream:
    assert 'android_unpack' not in symbols and 'android_length' not in symbols
    card = (pins/'EGLAB.BIN').read_bytes()
    nand = (pins/'nand-candidate.bin').read_bytes()
else:
    card = (out.parent/'EGDEV.BIN').read_bytes()
    nand = (pins/'boot.img').read_bytes()


def damaged(data):
    return data[:-1] + bytes([data[-1]^1])


def run(sd, flash, expected, lab=None):
    cpu = Uc(UC_ARCH_ARM,UC_MODE_ARM)
    cpu.mem_map(entry,0x4000)
    cpu.mem_write(entry,code)
    scratch, tree, kernel = 0x41000000,0x43000000,0x43100000
    cpu.mem_map(scratch,0xb00000)
    cpu.mem_map(tree,0xc00000)
    calls = []
    def stub(cpu,addr,size,name):
        n = 0
        if name != 'uart_puts':
            calls.append(name)
            assert cpu.reg_read(UC_ARM_REG_R0)==scratch
            data = sd if name=='sd_override' else flash
            if data:
                cpu.mem_write(scratch,data)
                n = len(data)
        cpu.reg_write(UC_ARM_REG_R0,n)
        cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))
    for name in ('sd_override','nand_bundle','uart_puts'):
        cpu.hook_add(UC_HOOK_CODE,stub,name,symbols[name],symbols[name])
    end = entry+0x4000
    for reg,val in ((UC_ARM_REG_R0,scratch),(UC_ARM_REG_R1,tree),(UC_ARM_REG_R2,kernel),
                    (UC_ARM_REG_SP,end-128),(UC_ARM_REG_LR,end)):
        cpu.reg_write(reg,val)
    cpu.emu_start(symbols['select_kernel'],end,timeout=30000000)
    assert cpu.reg_read(UC_ARM_REG_PC)==end
    assert cpu.reg_read(UC_ARM_REG_R0)==expected
    assert calls==(['sd_override'] if expected==1 else ['sd_override','nand_bundle'])
    if expected:
        if expected==1 and not upstream:
            dt = (out/'dev.dtb').read_bytes()
            z = (out.parent.parent/'out/zImage').read_bytes()
        else:
            folder = lab or pins
            dt = (folder/('sd.dtb' if expected==1 else 'nand.dtb')).read_bytes()
            z = (folder/'zImage').read_bytes()
        assert cpu.mem_read(tree,len(dt))==dt and cpu.mem_read(kernel,len(z))==z
    else:
        assert not any(cpu.mem_read(tree,40)) and not any(cpu.mem_read(kernel,48))


run(card,nand,1)
run(b'',nand,2)
run(damaged(card),nand,2)
run(b'',damaged(nand),0)
if upstream:
    run(b'',card,0)
    run(nand,nand,2)
    run(b'',b'ANDROID!'+bytes(2040),0)
print('Embedded ARM selector verified SD override, NAND fallback and corrupt media refusal')

if sys.argv[4:] == ['lab']:
    lab = out.parent/'upstream/images/fast'
    assert code == (pins/'ddr-media.bin').read_bytes()
    assert rom == (pins/'ddr-selector.bin').read_bytes()
    candidate = (lab/'nand-candidate.bin').read_bytes()
    assert len(candidate) <= 80 * 126976
    run(b'',candidate,2,lab)
    run(b'',damaged(candidate),0)
    run(b'',(lab/'EGLAB.BIN').read_bytes(),0)
    run(card,candidate,1)
    print('Pinned ARM selector accepted 6.18 NAND, refused bad CRC and wrong route, honored 5.10 SD override')

if sys.argv[4:] == ['splash']:
    lab = out.parent/'splash-nand'
    assert code == (lab/'ddr-media.bin').read_bytes() == (pins/'ddr-media.bin').read_bytes()
    assert (lab/'ddr-selector.bin').read_bytes().count(code)==1
    candidate = (lab/'boot.eg01').read_bytes()
    run(b'',candidate,2,lab)
    run(b'',damaged(candidate),0)
    run(card,candidate,1)
    print('Both NAND selectors accept the 5.10 splash bundle, reject corruption and honor SD')
