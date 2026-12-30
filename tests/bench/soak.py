#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Log a bounded NAND soak to the PC over TTL. No persistent device changes."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import re
from pathlib import Path
import shlex
import time

import serial
from check import command


def install(port):
    worker = Path(__file__).resolve().parents[2]/'experimental/lume/soak.sh'
    data = worker.read_text()
    # Use short lines even on BusyBox consoles without base64 or file transfer.
    for index in range(0, len(data), 150):
        chunk = data[index:index+150].replace('\\', '\\\\').replace('\n', '\\n')
        redirect = '>' if not index else '>>'
        command(port, "printf '%b' "+shlex.quote(chunk)+' '+redirect+' /run/soak.sh')
    if command(port, 'sha256sum /run/soak.sh') != [hashlib.sha256(data.encode()).hexdigest()+'  /run/soak.sh']:
        raise RuntimeError('RAM worker upload failed')


def sample(port):
    def read(cmd):
        return ' '.join(line for line in command(port, cmd)
                        if not re.match(r'\[\d+\][+-]?\s+', line))

    def numbers(cmd, count):
        values = [int(x) for x in read(cmd).split()]
        if len(values) != count:
            raise RuntimeError('Missing telemetry for '+cmd)
        return values

    record = dict(utc=datetime.now(timezone.utc).isoformat(),
                  uptime=float(read("cut -d' ' -f1 /proc/uptime")),
                  image=read('head -1 /run/ethergull.log'),
                  cpus=read('cat /sys/devices/system/cpu/online'),
                  watchdog=read('cat /sys/class/watchdog/watchdog0/state'),
                  lcd=read('pidof eg-lcd'),
                  spi=numbers("awk '/ 49 Level.*sun6i-spi/ {print $2+$3+$4+$5}' /proc/interrupts", 1)[0],
                  free_kib=numbers("awk '/^MemAvailable:/ {print $2}' /proc/meminfo", 1)[0],
                  temp_mc=numbers('cat /run/lume-hwmon/temp?_input', 2),
                  peak_mc=numbers('cat /run/lume-hwmon/temp?_highest', 2),
                  active=read('cat /run/eg-port'),
                  faults=read("dmesg | grep -Ei 'timeout transferring|WARNING:|BUG:|detected stall|Oops:|SPI transfer failed|kernel panic|out of memory' |tail -3"),
                  test=read('cat /run/soak.status 2>/dev/null'))
    for dev in ('eth0', 'eth1'):
        cmd = (f'for f in carrier carrier_changes statistics/rx_packets statistics/tx_packets '
               f'statistics/rx_errors statistics/tx_errors; do cat /sys/class/net/{dev}/$f; done')
        record[dev] = dict(zip(('link','changes','rx','tx','rx_errors','tx_errors'), numbers(cmd, 6)))
    if record['active'] in ('eth0','eth1'):
        record['internet'] = read("awk '{print $3,$5,$7,$8}' /run/eg-"+record['active']+'.internet 2>/dev/null')
    return record


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('log', type=Path)
    cli.add_argument('--serial', default='/dev/ttyUSB0')
    cli.add_argument('--minutes', type=int, default=1440)
    cli.add_argument('--interval', type=int, default=300)
    args = cli.parse_args()
    if not 1 <= args.minutes <= 2880 or not 10 <= args.interval <= 600:
        cli.error('Use 1–2880 minutes and a 10–600 second interval')
    with args.log.open('x') as log, serial.Serial(args.serial, 115200, timeout=5, exclusive=True) as port:
        command(port, '')
        if not any(line.endswith('NAND / NAND') for line in command(port,'head -1 /run/ethergull.log')):
            raise RuntimeError('Expected an installed NAND boot')
        install(port)
        start = time.monotonic()
        end = start+60*args.minutes
        next_test = start
        previous = None
        runs = 0
        failed = False
        while True:
            now = time.monotonic()
            item = sample(port)
            issues = []
            if item['faults'] or not item['lcd'] or item['watchdog'] != 'active' or item['cpus'] != '0-3':
                issues.append('kernel or service health')
            if previous:
                if item['uptime'] <= previous['uptime'] or item['image'] != previous['image']:
                    raise RuntimeError('Board restarted or changed')
                if item['spi'] <= previous['spi'] or item['lcd'] != previous['lcd']:
                    issues.append('LCD activity')
                for dev in ('eth0','eth1'):
                    if any(item[dev][key] != previous[dev][key] for key in ('changes','rx_errors','tx_errors')):
                        issues.append(dev+' counters')
                if item['test'] != 'PASS' and (item['test'] != 'RUNNING' or now >= min(next_test, end)):
                    issues.append('memory test')
            if now >= next_test and end-now >= 45 and item['test'] != 'RUNNING':
                rounds = 90 if runs == 0 and args.minutes >= 15 else 4
                command(port, f'echo RUNNING >/run/soak.status; (sh /run/soak.sh {rounds} >/run/soak.log 2>&1 && echo PASS >/run/soak.status || echo FAIL >/run/soak.status) &')
                item['started_digests'] = 4*rounds
                runs += 1
                next_test = now+3600
            item['issues'] = issues
            failed |= bool(issues)
            print(json.dumps(item), file=log, flush=True)
            previous = item
            if now >= end:
                break
            time.sleep(min(args.interval, max(0, end-time.monotonic())))
        if not runs or failed:
            raise SystemExit('Review telemetry for failures')
        print('Completed', args.minutes, 'minutes and', runs, 'memory rounds')


if __name__ == '__main__':
    main()
