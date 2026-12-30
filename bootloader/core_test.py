# SPDX-License-Identifier: GPL-2.0-only
"""One-shot, one-core diagnostic in volatile DDR. A reset ends the experiment."""
import secrets
import struct
import time


def start(command, read_ram, upload, out, core, check):
    helper = 0x440d0000
    page = 0x44200000+4096*core
    stub = (out/'secondary.bin').read_bytes()
    code = (out/'release.bin').read_bytes()
    check(0 < len(stub) <= 0xfc0 and 0 < len(code) <= 0xb80, 'unexpected probe size')
    check(read_ram(command, 0x07050070+4*core, 4) == bytes(4), 'core already assigned, reset into FEL')
    nonce = secrets.randbelow(0xfffffffe)+1
    upload(command, page, stub.ljust(0xfc0, b'\0')+struct.pack('<6I', nonce,0,0,0,0,core))
    upload(command, helper, code.ljust(0xb80, b'\0')+struct.pack('<II',core,nonce)+bytes(120))
    command('exe', hex(helper))
    time.sleep(0.3)
    record = struct.unpack('<32I', read_ram(command,helper+0xb80,128))
    challenge, mpidr, ctl, reply, done, target = struct.unpack('<6I',read_ram(command,page+0xfc0,24))
    print(f'CPU{core} result {record[-1]:#x} MPIDR {mpidr:#x} SCTLR {ctl:#x}')
    print('Status, request, core state before/after:', *(hex(x) for x in record[2:8]))
    check(record[-1]==0x45471100 and done==0x45470101 and target==core and
          challenge==nonce and reply==nonce^0xffffffff and not ctl&5 and
          (mpidr&0xffffff)==core, 'secondary unconfirmed, reset before retry')
    print(f'CPU{core} challenge verified. Core parked. Reset before booting Linux.')
