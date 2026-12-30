#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verify the dedicated port-2 profile through the Lume serial console."""
import argparse
from pathlib import Path
import re
import subprocess
import sys
import time

import serial

CASES = ('normal', 'portal', 'offline', 'no-gateway', 'no-dns', 'no-dhcp')


def command(port, text):
    port.write(text.encode()+b'\r')
    response = port.read_until(b'~ # ')
    if not response.endswith(b'~ # '):
        raise RuntimeError('Expected the EtherGull serial shell')
    return response.replace(b'\r\r\n', b'').decode(errors='replace').replace('\r', '').split('\n')[1:-1]


def sample(port):
    lines = command(port, 'for f in eg-port eg-eth1.lease eg-eth1.check eg-eth1.internet; do echo "$f $(cat /run/$f 2>/dev/null)"; done')
    return {row.split()[0]:row.split()[1:] for row in lines if row.startswith('eg-')}


def matches(case, data):
    if data.get('eg-port') != ['eth1']:
        return False
    lease = data.get('eg-eth1.lease')
    check = data.get('eg-eth1.check')
    web = data.get('eg-eth1.internet')
    if case == 'no-dhcp':
        return lease == check == web == []
    if lease != ['192.0.2.42','192.0.2.1','600'] or not check or len(check)!=4:
        return False
    if case == 'no-gateway':
        return check == ['--','--','--','SKIPPED']
    if check[:2] != ['192.0.2.1','0'] or not web or len(web)!=8:
        return False
    if case == 'no-dns':
        return check[3] in ('NO-ANSWER','ERROR') and web[6] in ('DNS','TIMEOUT')
    loss = '100' if case == 'offline' else '0'
    portal = 'POSSIBLE' if case == 'portal' else 'NONE'
    return check[3]=='RESOLVED' and web[2]==web[4]==loss and web[6]==portal


def exercise(port, dev, mac, case):
    # Bounce only the test port so the previous lease, probes and cache expire.
    command(port, 'ip link set eth1 down')
    try:
        for _ in range(60):
            time.sleep(1)
            if not sample(port).get('eg-port'):
                break
        else:
            raise RuntimeError('Previous DHCP session did not stop')
    finally:
        command(port, 'ip link set eth1 up')
    log = command(port, 'wc -l </run/ethergull.log')
    offset = int(log[-1])+1
    runner = Path(__file__).with_name('run.sh').resolve()
    with subprocess.Popen(['sudo','-n',runner,dev,mac,case,'auto'], stdin=subprocess.PIPE) as proc:
        try:
            started = time.monotonic()
            while time.monotonic()-started < 55:
                time.sleep(2)
                if proc.poll() is not None:
                    raise RuntimeError('Network fixture stopped')
                data = sample(port)
                if not matches(case, data):
                    continue
                if case == 'no-dhcp':
                    if time.monotonic()-started < 12 or not command(port, 'grep discover /run/eg-v4.log'):
                        continue
                evidence = command(port, f'tail -n +{offset} /run/ethergull.log | grep EtherGull-Lab; ip -6 -o addr show dev eth1 scope global')
                if not all(any(f'eth1 {proto} name=EtherGull-Lab port=Gi0/2 vlan=42' in line
                               for line in evidence) for proto in ('LLDP','CDP')):
                    continue
                if case=='normal' and '2001:db8:42:' not in ' '.join(evidence):
                    continue
                if command(port, 'cat /sys/class/net/eth0/statistics/tx_packets') != ['0']:
                    raise RuntimeError('PoE data port transmitted packets')
                print('PASS',case,data,flush=True)
                return
            raise RuntimeError(f'{case} timed out: {data}, {evidence if "evidence" in locals() else "no discovery check"}')
        finally:
            if proc.poll() is None:
                proc.stdin.write(b'stop\n')
                proc.stdin.close()
                if proc.wait(timeout=10):
                    raise RuntimeError('Fixture cleanup failed')


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('interface')
    cli.add_argument('--serial', default='/dev/ttyUSB0')
    cli.add_argument('--case', action='append', choices=CASES)
    args=cli.parse_args()
    with serial.Serial(args.serial,115200,timeout=4,exclusive=True) as port:
        command(port,'')
        info=command(port,'test -e /run/eg-eth0.disabled && cat /run/eg-profile /sys/class/net/eth1/address; cat /sys/class/net/eth0/statistics/tx_packets')
        if len(info)!=3 or not re.fullmatch(r'active yes yes 1000 42 192\.0\.2\.1 (RAM|CARD) yes no yes',info[0]) or info[2]!='0':
            sys.exit('Expected the port 2 bench profile with eth0 idle')
        for case in args.case or CASES:
            exercise(port,args.interface,info[1],case)


if __name__=='__main__':
    main()
