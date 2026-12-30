# SPDX-License-Identifier: GPL-2.0-only
"""Update one verified Boot0 slot on the bench Lume via an initialized FEL session."""
import struct
import zlib
from pathlib import Path
from nand_plan import BLOCK, PAGE, SPARE, PAGES, plan
from redundancy import next_block
from fel_test import check, read_ram, require_park_free
from install import upload, OUT, ROOT

BASE=0x440e0000
BOX=BASE+0x2fc0
EXPECTED=0x44400000
DESIRED=0x44420000


def request(slot, before, after, commit):
    mode=0x45475752 if commit else 0x45475453
    return struct.pack('<6I',mode,slot,slot^0xffffffff,mode^0xffffffff,
                       zlib.crc32(before),zlib.crc32(after))


def valid_features(config, capture_only=False):
    # Linux spinand_init_flash() clears the volatile block lock on probe.
    # A warm FEL return can therefore retain SR2=0x19 with SR1=0. Only
    # the read-only archive path accepts this state, never the slot writer.
    return config in (bytes.fromhex('001800'), bytes.fromhex('7c1900')) or (
        capture_only and config == bytes.fromhex('001900'))


def snapshot(command, *, capture_only=False):
    """Use the independently built read-only probe for before/after images."""
    entry=0x44001000
    probe=(OUT/'nand.bin').read_bytes()
    check(0<len(probe)<0xbf8, 'unexpected reader size')
    upload(command,entry,probe)
    pages=bytearray()
    config=None
    for first in range(0,512,16):
        upload(command,entry+0xbf8,struct.pack('<II',first,0))
        command('exe',hex(entry))
        check(read_ram(command,entry+0xbfc,4)==struct.pack('<I',0x45470800),'read failed')
        data=read_ram(command,0x44100000,8+16*(PAGE+SPARE))
        if config is None:
            config=data[5:8]
            print('NAND SR1/2/3',config.hex(),flush=True)
        check(data[:3]==bytes.fromhex('efaa22') and data[5:8]==config and
              valid_features(config, capture_only),
              'NAND ID, ECC or protection mismatch')
        pages.extend(data[8:])
    return bytes(pages)


def blocks(raw):
    stride=PAGE+SPARE
    check(len(raw)==8*PAGES*stride,'incomplete Boot0 read')
    for i in range(0,len(raw),stride):
        check(raw[i+PAGE:i+PAGE+64]==b'\xff'*64,'marked block or unexpected OOB data')
    data=b''.join(raw[i:i+PAGE] for i in range(0,len(raw),stride))
    return [data[i:i+BLOCK] for i in range(0,len(data),BLOCK)]


def main():
    import argparse
    import hashlib
    import re
    import subprocess
    import time
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--device',required=True)
    cli.add_argument('--tool',default='sunxi-fel')
    cli.add_argument('--sudo',action='store_true')
    cli.add_argument('--backup',type=Path,required=True)
    cli.add_argument('--candidate',type=Path,required=True)
    cli.add_argument('--sha256',required=True)
    cli.add_argument('--slot',type=int,choices=(0,1),required=True)
    cli.add_argument('--commit',action='store_true',help='erase and replace this one block')
    cli.add_argument('--restore',action='store_true',help='reverse a verified migration')
    cli.add_argument('--upgrade-from',type=Path,help='archived running production directory with ddr-selector.bin or fast.bin, nand.dtb, zImage')
    cli.add_argument('--previous-sha256',help='expected installed loader hash')
    args=cli.parse_args()
    if bool(args.upgrade_from)!=bool(args.previous_sha256) or (args.restore and args.upgrade_from):
        cli.error('upgrade requires both previous loader options and excludes restore')
    check(re.fullmatch(r'[0-9]{3}:[0-9]{3}',args.device),'USB bus:device required')

    def command(*words):
        prefix=['sudo','-n'] if args.sudo else []
        return subprocess.check_output([*prefix,args.tool,'-d',args.device,*words],timeout=20)

    candidate=args.candidate.read_bytes()
    check(hashlib.sha256(candidate).hexdigest()==args.sha256,'candidate hash changed')
    original=(args.backup/'mtd0.bin').read_bytes()
    pages=(args.backup/'boot0-pages.bin').read_bytes()
    plan(original,candidate,pages)
    factory=original[:BLOCK]
    target=candidate.ljust(BLOCK,b'\xff')
    check(target!=factory,'candidate matches factory')
    previous=None
    if args.upgrade_from:
        previous_path=args.upgrade_from/'ddr-selector.bin'
        if not previous_path.exists():
            previous_path=args.upgrade_from/'fast.bin'
        old=previous_path.read_bytes()
        check(hashlib.sha256(old).hexdigest()==args.previous_sha256,'previous hash mismatch')
        plan(original,old,pages)
        previous=old.ljust(BLOCK,b'\xff')
        check(previous not in (factory,target),'bad previous loader')
    check(b'AWUSBFEX soc=00001922' in command('version'),'wrong FEL SoC')
    require_park_free(command)
    check(read_ram(command,0x44000bfc,4)==struct.pack('<I',0x45470500),'initialize DDR first')
    if not args.restore:
        # The read-only selector must have selected and verified this build.
        check(read_ram(command,0x440b2ffc,4)==struct.pack('<I',0x45470b02),'select NAND first')
        dt, kernel=OUT/'nand.dtb', ROOT/'out/zImage'
        if args.upgrade_from:
            dt, kernel=args.upgrade_from/'nand.dtb',args.upgrade_from/'zImage'
            code=(args.candidate.parent/'ddr-media.bin').read_bytes()
            check(0<len(code)<0x2ff8 and candidate.count(code)==1 and
                  read_ram(command,0x440b0000,len(code))==code,'selector differs from candidate')
            from linux_handoff import validate
            validate(kernel.read_bytes(),dt.read_bytes())
        for base,path in [(0x43000000,dt),(0x43100000,kernel)]:
            payload=path.read_bytes()
            for i in range(0,len(payload),1<<20):
                part=payload[i:i+(1<<20)]
                check(read_ram(command,base+i,len(part))==part,'staged payload mismatch')
    slot=args.slot
    live=snapshot(command)
    current=blocks(live)
    stride=PAGES*(PAGE+SPARE)
    check(live[2*stride:]==pages[2*stride:],'factory recovery slots changed')
    if args.restore:
        check(current[slot]!=factory,'slot already factory')
        check(current[1-slot] in (factory,target),'other slot unknown')
        desired=factory[:65536]
    else:
        check(next_block(current,factory,target,previous)==slot,'not the next migration slot')
        if previous is None:
            check(live[slot*stride:(slot+1)*stride]==pages[slot*stride:(slot+1)*stride],
                  'destination differs from physical backup')
        else:
            check(current[slot]==previous,'destination differs from previous loader')
            check(snapshot(command)==live,'physical snapshots differ')
        desired=candidate
    print('Verified all eight slots, destination',slot,'restore' if args.restore else 'install',flush=True)
    if args.commit:
        dump=args.backup/f'before-slot{slot}-{time.time_ns()}.bin'
        with dump.open('xb') as output:
            output.write(live)
        check(dump.read_bytes()==live,'backup mismatch')
    code=(OUT/'boot0-update.bin').read_bytes()
    check(0<len(code)<BOX-BASE,'invalid updater')
    upload(command,BASE,code)
    upload(command,EXPECTED,current[slot])
    upload(command,DESIRED,desired)
    for commit in ([False,True] if args.commit else [False]):
        upload(command,BASE+0x2ffc,bytes(4))
        upload(command,BOX,request(slot,current[slot],desired,commit))
        command('exe',hex(BASE))
        status,=struct.unpack('<I',read_ram(command,BASE+0x2ffc,4))
        check(status==0x45470800,f'Boot0 helper status {status:#x}, stop and inspect')
        print('Block write and on-board verification passed' if commit else 'Read-only preflight passed',flush=True)
    if args.commit:
        post=snapshot(command)
        current[slot]=desired.ljust(BLOCK,b'\xff')
        check(blocks(post)==current,'independent full readback failed')
        start=slot*stride
        end=start+stride
        check(live[:start]==post[:start] and live[end:]==post[end:],'neighbor changed')
        if args.restore:
            check(post[start:end]==pages[start:end],'factory spare bytes differ')
        print('Eight blocks checked, seven neighbors physically unchanged, slot',slot,
              hashlib.sha256(current[slot]).hexdigest())


if __name__=='__main__':
    main()
