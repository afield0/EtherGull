#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Summarize a cold-boot directory or a live JSONL soak log without device access."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median


def boots(folder):
    traces = sorted(folder.glob('*.log'))
    rows = [json.loads(path.read_text()) for path in sorted(folder.glob('*.json'))]
    print(f'{len(rows)} completed boots, {len(traces)} UART traces')
    if not rows:
        return
    print('Firmware', dict(Counter(row['firmware'] for row in rows)))
    print('DDR retries', sum(r['ddr_retry'] for r in rows), 'SD retries', sum(r['sd_retry'] for r in rows))
    print('Seconds from first DDR banner (min / median / max)')
    for field in ('estimated_backlight_s', 'handoff', 'backlight', 'carrier'):
        values = [r[field] if field in r else r['seconds_from_first_banner'][field] for r in rows]
        print(f'{field:24} {min(values):.4f} / {median(values):.4f} / {max(values):.4f}')
    print('NAND read duration', f"{median(r['payload_read_s'] for r in rows):.4f}", 's median')


def soak(path):
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    if not rows:
        raise SystemExit('No samples yet')
    first, last = rows[0], rows[-1]
    print(last['image'])
    print(len(rows), 'samples;', round((last['uptime']-first['uptime'])/3600, 3), 'hours observed')
    print('Memory available (KiB) min', min(r['free_kib'] for r in rows))
    for i, label in enumerate(('CPU','DDR')):
        print(label, 'peak C', max(r['peak_mc'][i] for r in rows)/1000)
    print('LCD SPI interrupts', last['spi']-first['spi'])
    print('Watchdog', dict(Counter(r['watchdog'] for r in rows)))
    print('Memory digests started', sum(r.get('started_digests', 0) for r in rows))
    print('Latest memory status', last['test'])
    for dev in ('eth0','eth1'):
        print(dev, {key: last[dev][key]-first[dev][key] for key in first[dev] if key != 'link'})
    print('Internet samples', dict(Counter(r.get('internet','') for r in rows)))
    print('Alerts', dict(Counter(issue for r in rows for issue in r['issues'])))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('path', type=Path)
    args = cli.parse_args()
    if args.path.is_dir():
        boots(args.path)
    else:
        soak(args.path)
