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


def boot(command, read_ram, upload, console, log_path=None, *, lab=False, fast=False, stage_card=False, maintenance=False, profile=None):
    import serial
    from launch import ENTRY, enter, preflight
    preflight(command, read_ram)
    if lab:
        import lab_boot
        lab_boot.check_clocks(lambda addr: int.from_bytes(read_ram(command,addr,4),'little'),fast)
        images = lab_boot.pair(fast=fast)
        if profile:
            from lab_media import profile_pair
            check(fast and not stage_card and not maintenance, 'profile requires standalone fast FEL')
            images = profile_pair(images, profile)
        if maintenance:
            check(fast and not stage_card, 'maintenance requires a standalone FEL RAM session')
            from lab_media import maintenance_pair
            images = maintenance_pair(images)
        if stage_card:
            from lab_media import staging
            images = staging(images)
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
