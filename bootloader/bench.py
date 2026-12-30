#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Find a Lume in FEL and run one RAM trial. Power control is opt-in."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

from install import OUT

USB = Path('/sys/bus/usb/devices')
HERE = Path(__file__).resolve().parent


def find_device(path, root=USB):
    matches = []
    for node in root.iterdir():
        if path and node.name != path:
            continue
        try:
            if ((node/'idVendor').read_text().strip(), (node/'idProduct').read_text().strip()) != ('1f3a','efe8'):
                continue
            bus, address = (int((node/key).read_text()) for key in ('busnum','devnum'))
        except FileNotFoundError:
            continue
        matches.append((node.name, f'{bus:03}:{address:03}'))
    if len(matches)>1:
        raise ValueError('multiple FEL devices, specify --usb-path')
    return matches[0] if matches else None


def connect(args):
    prior = None
    if args.cycle_hook:
        prior = find_device(args.usb_path)
        subprocess.run([args.cycle_hook, 'cycle'], check=True, timeout=30)
    deadline = time.monotonic()+args.wait
    while time.monotonic()<deadline:
        device = find_device(args.usb_path)
        if device and device != prior:
            path, address = device
            prefix = ['sudo','-n'] if args.sudo else []
            version = subprocess.check_output(prefix+[args.tool,'-d',address,'version'], timeout=10)
            if not re.search(rb'AWUSBFEX soc=0*1922\b', version) or b'scratchpad=00068000' not in version:
                raise ValueError('unexpected FEL ROM')
            print(f'USB {path} at {address}: {version.decode().strip()}', flush=True)
            return address
        time.sleep(.25)
    raise TimeoutError('no fresh FEL enumeration, check power, cable and card')


def trial(args, address, folder):
    common = ['--device',address,'--tool',args.tool]
    if args.sudo:
        common.append('--sudo')
    capture = ['--console',args.console,'--log',str(folder/'uart.log')]
    python = [sys.executable,'-B']
    if args.action=='sd':
        command = python+[HERE/'fel_reset.py','--sd',*common,*capture]
    else:
        install = python+[HERE/'install.py',*common]
        if args.action=='lab-fast':
            subprocess.run(install+['init-fast'],check=True,timeout=90)
            for mhz in ('480','720','1008'):
                subprocess.run(install+['cpu-clock','--mhz',mhz],check=True,timeout=60)
            command = install+['boot-lab','--fast',*capture]
        else:
            subprocess.run(install+['init'], check=True, timeout=90)
            action = 'boot-lab' if args.action=='lab' else 'boot-smp'
            command = install+[action,*capture]
    with (folder/'result.txt').open('xb') as log:
        result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=180)
    print((folder/'result.txt').read_text(errors='replace'), end='', flush=True)
    if result.returncode==75:
        return False
    result.check_returncode()
    return True


def run(args):
    if args.action=='probe':
        connect(args)
        return
    for attempt in range(args.retries+1):
        folder = Path(tempfile.mkdtemp(prefix=args.action+'-', dir=OUT))
        print(f'Attempt {attempt+1} in {folder}', flush=True)
        if trial(args, connect(args), folder):
            return
    raise TimeoutError('no login after launch, see UART log')


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action', choices=['probe','sd','kernel','lab','lab-fast'])
    cli.add_argument('--usb-path', help='physical USB port, e.g. 1-2.3')
    cli.add_argument('--console', default='/dev/ttyUSB0')
    cli.add_argument('--tool', default='sunxi-fel')
    cli.add_argument('--sudo', action='store_true', help='use sudo -n for sunxi-fel only')
    cli.add_argument('--wait', type=int, default=30, help='seconds to wait for FEL')
    cli.add_argument('--cycle-hook', type=Path, help='absolute executable for a single dedicated PoE port')
    cli.add_argument('--retries', type=int, choices=range(3), default=0)
    args = cli.parse_args()
    if args.wait<=0 or (args.usb_path and not re.fullmatch(r'\d+-\d+(?:\.\d+)*',args.usb_path)):
        cli.error('expected positive wait and a physical USB port')
    if args.cycle_hook and not (args.usb_path and args.cycle_hook.is_absolute()
                                and args.cycle_hook.is_file() and os.access(args.cycle_hook,os.X_OK)):
        cli.error('cycling needs --usb-path and an absolute executable --cycle-hook')
    if args.retries and (not args.cycle_hook or args.action=='probe'):
        cli.error('retries require a boot action and --cycle-hook')
    if not shutil.which(args.tool):
        cli.error('set --tool to the sunxi-fel executable')
    if args.action!='probe':
        import serial
        with serial.Serial(args.console,115200,timeout=.1,exclusive=True):
            pass
        if args.action=='sd':
            from fel_reset import binary
            binary(OUT,True)
        else:
            if args.action in ('lab','lab-fast'):
                import lab_boot
                lab_boot.pair(fast=args.action=='lab-fast')
                if args.action=='lab-fast':
                    for name in ('chain-fast.bin','cpu-clock.bin','clock-probe.bin'):
                        if not (OUT/name).stat().st_size:
                            cli.error(f'empty {name}')
            else:
                from smp_boot import manifest, pair
                if manifest(pair()) != (OUT/'smp.sha256').read_text():
                    cli.error('rebuild the SMP image and manifest')
            for name in ('chain.bin','stage2.bin','launch.bin'):
                if not (OUT/name).stat().st_size:
                    cli.error(f'empty {name}')
    run(args)


if __name__=='__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
