#!/usr/bin/env python3
"""Enable temporary DHCP and SSH on the non-PoE port via an EtherGull serial shell."""
import base64
import hashlib
import ipaddress
import os
from pathlib import Path
import re
import serial
import subprocess
import sys

os.umask(0o077)
dev = Path(__file__).resolve().parents[1] / 'build/dev'
os.chdir(dev)
data = Path('dropbearmulti.gz').read_bytes()
key = Path('id_ed25519')
if not key.exists():
    subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(key)], check=True)
pub = subprocess.check_output(['ssh-keygen', '-y', '-f', str(key)]).decode().split()
if pub[0] != 'ssh-ed25519' or not re.fullmatch('[A-Za-z0-9+/=]+', pub[1]):
    raise ValueError('Bad development key')

with serial.Serial(sys.argv[1] if len(sys.argv)>1 else '/dev/ttyUSB0',
                   115200, timeout=3, exclusive=True) as port:
    def command(line):
        port.write(line.encode() + b'\r')
        result = port.read_until(b'\n# ')
        if not result.endswith(b'\n# '):
            raise RuntimeError(result[-180:])
        return result.decode(errors='replace').replace('\r','')

    port.write(b'\r')
    banner = port.read_until(b'\n# ')
    if b'ethergull login:' in banner:
        command('root')
    elif not banner.endswith(b'\n# '):
        raise RuntimeError('Need an EtherGull login or root shell')
    command('stty -echo')
    try:
        def checked(line):
            result = command(line + ' && echo EG_OK')
            if 'EG_OK\n' not in result:
                raise RuntimeError(result[-300:])
            return result

        checked("uname -r | grep -q -- '-ethergull$' && grep -Eq '^(rootfs|none) / rootfs ' /proc/mounts"
                " && grep -q '^tmpfs /run ' /proc/mounts && grep -qx 1 /sys/class/net/eth1/carrier")
        managed = 'MANAGED' in command('test ! -x /usr/bin/eg-network || echo MANAGED')
        if managed:
            checked('grep -Eq "^(development|active) " /run/eg-profile && grep -qx eth1 /run/eg-port'
                    ' && ip -4 addr show eth1 | grep -q "inet "')
        checked('umask 077 && mkdir /run/egdev && cd /run/egdev')
        print('Transferring SSH tools to RAM', flush=True)
        for offset in range(0, len(data), 360):
            chunk = base64.b64encode(data[offset:offset+360]).decode()
            checked(f'echo {chunk} >> tools.b64')
        checked('base64 -d tools.b64 > tools.gz && sha256sum tools.gz | grep -q ^'
                + hashlib.sha256(data).hexdigest())
        checked('gunzip -c tools.gz > dropbearmulti && chmod 700 dropbearmulti'
                ' && ln -s dropbearmulti dropbear && ln -s dropbearmulti dropbearkey'
                ' && ln -s /run/egdev/dropbearmulti /usr/bin/scp')
        checked(f"echo '{pub[0]} {pub[1]}' > authorized_keys")
        port.timeout = 15
        info = checked('./dropbearkey -t ed25519 -f hostkey')
        host = re.search(r'^ssh-ed25519 [A-Za-z0-9+/=]+', info, re.M).group()
        if not managed:
            checked('udhcpc -n -i eth1 -p /run/egdev/dhcp.pid >dhcp.log 2>&1')
        addr = str(ipaddress.IPv4Address(re.search(r'inet ([0-9.]+)/', checked('ip -4 addr show eth1')).group(1)))
        checked(f'./dropbear -E -r /run/egdev/hostkey -D /run/egdev -P /run/egdev/ssh.pid -p {addr}:2222 2>ssh.log')
        Path('known_hosts').write_text(f'[{addr}]:2222 {host}\n')
        Path('address').write_text(addr+'\n')
        print('SSH host key pinned via serial for',addr)
    finally:
        command('cd / && stty echo; echo')
