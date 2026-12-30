#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verify and launch the production four-core kernel over FEL."""
import hashlib
from linux_handoff import ROOT, check, prepare

OUT = ROOT/'build/bootloader'


def pair():
    images = prepare()
    check(images[1][1] == (ROOT/'build/kernel/arch/arm/boot/zImage').read_bytes(),
          'rebuild the production image')
    return images


def manifest(images):
    return ''.join(f'{hashlib.sha256(data).hexdigest()}  {addr:#x}\n' for addr,data in images)


def boot(command, read_ram, upload, console, log_path=None, *, lab=False):
    import serial
    from launch import ENTRY, enter, preflight
    preflight(command, read_ram)
    if lab:
        import lab_boot
        # This DT describes only the ROM clock profile. No PLL changes.
        for addr, expected in ((0x02002340,0xb8001400), (0x08140018,0x03000000),
                               (0x08140020,13)):
            check(int.from_bytes(read_ram(command,addr,4),'little')==expected,
                  'lab requires the 480 MHz FEL clock profile')
        images = lab_boot.pair()
        check(log_path, 'lab boot requires a separate log')
    else:
        images = pair()
        check(manifest(images) == (OUT/'smp.sha256').read_text(), 'SMP manifest mismatch')
    code = (OUT/'launch.bin').read_bytes()
    check(0 < len(code) <= 0xbf8 and len(code)%4 == 0, 'bad launcher')
    with serial.Serial(console, 115200, timeout=0.2, exclusive=True) as port:
        for address, data in images:
            for i in range(0,len(data),1<<20):
                upload(command,address+i,data[i:i+(1<<20)])
            print(f'Verified {len(data)} bytes at {address:#x}',flush=True)
        upload(command, ENTRY, code)
        log_path = log_path.resolve() if log_path else OUT/'smp-serial.log'
        enter(command, port, log_path, lab=lab)
    log = log_path.read_bytes()
    if not lab:
        check_smp(log)
    print('Linux confirmed four CPUs')


def check_smp(log):
    check(b'arch_timer: cp15 timer(s) running at 24.00MHz (phys).' in log,
          '24 MHz physical timer not confirmed')
    check(b'detected stall' not in log and b'kthread starved' not in log,
          'CPU stall during boot')
    check(b'EtherGull native SMP ready' in log and b'Brought up 1 node, 4 CPUs' in log,
          'Linux booted but four CPUs unconfirmed')


if __name__=='__main__':
    result = manifest(pair())
    (OUT/'smp.sha256').write_text(result)
    print(result,end='')
