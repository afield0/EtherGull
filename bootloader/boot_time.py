#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Passive serial boot timing. No console commands."""
import argparse
import json
import time
from pathlib import Path

START = {'factory': b'HELLO! BOOT0', 'sd': b'DDR3 start', 'fast-sd': b'DDR3 start', 'nand': b'DDR3 start'}
ROUTE = {'factory': b'U-Boot 20', 'sd': b'EtherGull direct microSD', 'fast-sd': b'Fast SD / SD', 'nand': b'NAND / NAND'}
LINUX = b'EtherGull Linux entry=43100000 dtb=43000000'


class Capture:
    def __init__(self, route):
        self.route = route
        self.markers = {
            'start': START[route],
            'source': ROUTE[route],
            'handoff': b'Starting kernel ...' if route == 'factory' else LINUX,
            'lcd_process': b'EtherGull link screen starting',
            'login': b'ethergull login:',
            'interfaces': b'EtherGull Ethernet devices present',
            'backlight': b'EtherGull backlight at ',
            'carrier': b'EtherGull carrier at ',
        }
        self.data = bytearray()
        self.times = {}
        # Match repeated DDR markers in order, even across USB packet boundaries.
        self.phases = []
        if route in ('nand', 'fast-sd', 'sd'):
            for rate in ('480', '933'):
                if rate=='933' and route=='sd':
                    break
                self.phases.append((rate+'_start', START[route] if rate=='480' else b'DDR3 933 MHz'))
                for tag in ('locking', 'controller', 'pads', 'dfi', 'train'):
                    self.phases.append((rate+'_'+tag, tag.encode()+b'\r\n'))
                self.phases.extend([(rate+'_trained', b'DDR3 trained'),
                                    (rate+'_tested', b'DDR3 address test OK')])
            if route=='fast-sd':
                self.phases.extend([('sd_mounted', b'SD mounted'),
                                    ('sd_read', b'SD payload read')])
            if route=='nand':
                self.phases.extend([('nand_mapped', b'NAND mapped'),
                                    ('nand_read', b'NAND payload read')])
        self.phase_times = {}
        self.cursor = 0

    def feed(self, chunk, now):
        self.data.extend(chunk)
        if len(self.data)>2**20:
            raise ValueError('capture exceeded 1 MiB')
        other = b'DDR3 start' if self.route=='factory' else b'HELLO! BOOT0'
        if other in self.data or b'Kernel panic' in self.data or self.data.count(START[self.route])>1:
            raise ValueError('wrong boot route, restart or kernel panic')
        if self.route == 'nand' and (b'NAND / SD' in self.data or b'FEL / NAND' in self.data):
            raise ValueError('expected direct NAND boot')
        if b'detected stall' in self.data or b'kthread starved' in self.data:
            raise ValueError('kernel stall')
        for key, token in self.markers.items():
            if key not in self.times and token in self.data:
                self.times[key] = now
        if b'DDR3 keep 480 MHz' in self.data and self.phases:
            if b'DDR3 933 MHz' in self.data:
                raise ValueError('conflicting DDR profiles')
            self.phases = [p for p in self.phases if not p[0].startswith('933_')]
        while len(self.phase_times)<len(self.phases):
            key, token = self.phases[len(self.phase_times)]
            pos = self.data.find(token, self.cursor)
            if pos<0:
                break
            self.phase_times[key] = now
            self.cursor = pos+len(token)
        if 'handoff' in self.times:
            order = [self.data.find(self.markers[k]) for k in ('start','source','handoff')]
            if not 0 <= order[0] < order[1] < order[2]:
                raise ValueError('missing source or invalid boot order')
        if 'login' in self.times and ('handoff' not in self.times or
                                      self.data.find(self.markers['login']) < self.data.find(self.markers['handoff'])):
            raise ValueError('login without expected handoff')

    def phase_result(self):
        return {key: round(self.phase_times[key]-self.times['start'], 4)
                if key in self.phase_times else None for key, _ in self.phases}

    def result(self):
        if 'login' not in self.times:
            raise ValueError('no verified login')
        return {k: round(self.times[k]-self.times['start'], 4) if k in self.times else None
                for k in self.markers}


def main():
    import serial
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('route', choices=START)
    cli.add_argument('--console', default='/dev/ttyUSB0')
    cli.add_argument('--log', type=Path, help='save UART evidence to a new file')
    cli.add_argument('--seconds', type=int, default=60)
    args = cli.parse_args()
    capture = Capture(args.route)
    from contextlib import nullcontext
    with serial.Serial(args.console, 115200, timeout=0.1, exclusive=True) as port, \
            (args.log.open('xb') if args.log else nullcontext()) as log:
        port.reset_input_buffer()
        print('Listening. Start the board now.', flush=True)
        end = time.monotonic()+args.seconds
        while time.monotonic()<end:
            part = port.read(port.in_waiting or 1)
            if part:
                now = time.monotonic()
                if log:
                    log.write(part)
                    log.flush()
                capture.feed(part, now)
                if len(capture.times)==len(capture.markers):
                    break
    print(json.dumps({'route': args.route, 'seconds_from_first_banner': capture.result(),
                      'loader_seconds_from_first_banner': capture.phase_result()}))


if __name__=='__main__':
    main()
