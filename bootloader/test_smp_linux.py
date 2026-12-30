# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the actual ARM kernel callbacks with synthetic T153 registers."""
from pathlib import Path
import struct
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC

root = Path(__file__).resolve().parents[1]/'build/kernel'
symbols = {line[2]: int(line[0], 16) for line in
           (row.split() for row in (root/'System.map').read_text().splitlines()) if len(line)==3}
data = (root/'arch/arm/boot/Image').read_bytes()
base = symbols['_text']
idle, cluster = 0x07050000, 0x09010000
uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
uc.mem_map(0xc0000000, 0x2000000)
uc.mem_write(base, data)
uc.mem_map(idle, 8192)
uc.mem_map(cluster, 4096)


def put(address, value):
    uc.mem_write(address, struct.pack('<I', value))


def get(address):
    return int.from_bytes(uc.mem_read(address, 4), 'little')


# Model CONFIG_ARM_PATCH_PHYS_VIRT as the kernel does for 0x40000000 DDR.
# Limit this to the callback's annotated virt-to-physical ADD instruction.
pv = data[symbols['__pv_table_begin']-base:symbols['__pv_table_end']-base]
for addr, in struct.iter_unpack('<I', pv):
    if symbols['lume_boot_secondary'] <= addr < symbols['lume_boot_secondary']+512:
        assert get(addr)&0xfff == 0x481
        put(addr, (get(addr)&~255)|0x80)

events = []
clock = 0
timeout = False


def mock(cpu, addr, size, name):
    global clock
    if name == 'of_machine_is_compatible':
        cpu.reg_write(UC_ARM_REG_R0, 1)
    elif name == 'ioremap':
        assert cpu.reg_read(UC_ARM_REG_R0) in (idle, cluster)
    elif name == 'ktime_get':
        clock += 200000000
        cpu.reg_write(UC_ARM_REG_R0, clock)
        cpu.reg_write(UC_ARM_REG_R1, 0)
    cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))


def write(cpu, kind, addr, size, value, opaque):
    events.append((addr, value))


def read(cpu, kind, addr, size, value, opaque):
    if get(addr)==0x10001 and not timeout:
        put(addr, 1)


def call(name, arg):
    end = 0xc1f00000
    uc.reg_write(UC_ARM_REG_SP, end)
    uc.reg_write(UC_ARM_REG_LR, end)
    uc.reg_write(UC_ARM_REG_R0, arg)
    uc.emu_start(symbols[name], end, count=10000)
    assert uc.reg_read(UC_ARM_REG_PC)==end
    return uc.reg_read(UC_ARM_REG_R0)


for name in ('ioremap', 'iounmap', 'of_machine_is_compatible', 'printk', 'arm_heavy_mb', 'ktime_get'):
    uc.hook_add(UC_HOOK_CODE, mock, name, symbols[name], symbols[name])
uc.hook_add(UC_HOOK_MEM_WRITE, write, None, idle, idle+8191)
uc.hook_add(UC_HOOK_MEM_READ, read, None, idle+0x1084, idle+0x108c)
for i in range(4):
    put(symbols['__cpu_logical_map']+4*i, i)
    put(idle+0x1070+4*i, 0x32 if i else 0x31)
    put(idle+0x1080+4*i, 1)
    put(idle+0x1050+4*i, 255 if i else 0)
    put(cluster+0x60+4*i, 0x20006 if i else 0x40507)
put(idle+0x1140, 2)
put(idle+0x1144, 1)
call('lume_prepare_cpus', 4)
assert events == [(idle+0x1144,24), (idle+0x1140,24), (idle+0x1100,0x16aa0000), (idle+0x1100,0xaa160001)]
events.clear()
assert call('lume_boot_secondary', 0) == 2**32-22 and not events
for i in (1,2,3):
    timeout = i == 3
    assert call('lume_boot_secondary', i) == (2**32-110 if timeout else 0)
    assert events == [(idle+0x70+4*i, symbols['secondary_startup']-0x80000000),
                      (idle+0x1080+4*i, 0x10001)]
    events.clear()
    assert call('lume_boot_secondary', i) == 2**32-16 and not events
print('Linked Linux CPU method, secondary entry, timeout and repeat refusal passed')

from smp_boot import check_smp, pair, manifest, OUT

images = pair()
assert manifest(images) == (OUT/'smp.sha256').read_text()
assert b'arm,cpu-registers-not-fw-configured\0' in images[0][1]
from linux_handoff import prepare, ROOT
for source in ('sd', 'nand', 'nand-sd', 'fel', 'fel-sd'):
    (_, tree), (_, kernel) = prepare(source)
    assert kernel == images[1][1]
    assert (b"loglevel=7 " if source.startswith("fel") else b"loglevel=4 ") in tree
    assert tree.count(b'ethergull,t153-smp\0') == 4
    assert b'arm,cpu-registers-not-fw-configured\0' in tree
    assert b'maxcpus=4 ' in tree and b'ethergull_source='+source.encode()+b'\0' in tree
factory = (ROOT/'out/lume.dtb').read_bytes()
assert b'ethergull,t153-smp' not in factory and b'psci\0' in factory
assert b'arm,cpu-registers-not-fw-configured' not in factory
timer = b'arch_timer: cp15 timer(s) running at 24.00MHz (phys).'
ok = timer+b'\nEtherGull native SMP ready\nsmp: Brought up 1 node, 4 CPUs\n'
check_smp(ok)
for bad in (ok.replace(b'phys', b'virt'), ok.replace(b'4 CPUs', b'1 CPU'),
            ok+b'rcu_preempt self-detected stall', ok+b'rcu_preempt kthread starved'):
    try:
        check_smp(bad)
    except ValueError:
        continue
    raise AssertionError('accepted invalid boot evidence')
print('SMP timer property, manifest and stall detection passed')
