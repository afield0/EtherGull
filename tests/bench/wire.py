#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Count Ethernet headers received on a dedicated USB cable, without saving payloads."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import socket
import struct
import time

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('dev')
cli.add_argument('expect', choices=('active', 'silent'))
cli.add_argument('--seconds', default=90, type=int)
args = cli.parse_args()
dev = Path('/sys/class/net')/args.dev
if not 5 <= args.seconds <= 900 or not any(x.startswith('usb') for x in (dev/'device').resolve().parts) or (dev/'wireless').exists() or (dev/'master').exists():
    cli.error('Use a dedicated USB Ethernet adapter for 5 to 900 seconds')
with socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3)) as capture:
    capture.bind((args.dev, 0))
    capture.settimeout(.2)
    os.setgroups([])
    os.setgid(65534)
    os.setuid(65534)
    start = prev = time.monotonic()
    print('Listening on', args.dev, flush=True)
    counts = Counter()
    linked = 0
    while time.monotonic()-start < args.seconds:
        try:
            header, address = capture.recvfrom(14)
            if address[2] != socket.PACKET_OUTGOING:
                counts[header[12:14].hex()] += 1
        except socket.timeout:
            pass
        now = time.monotonic()
        if (dev/'carrier').read_text().strip() == '1':
            linked += now-prev
        prev = now
    # Linux SOL_PACKET, PACKET_STATISTICS
    total, drops = struct.unpack('II', capture.getsockopt(263, 6, 8))
    print(json.dumps(dict(received=counts, drops=drops, linked_s=round(linked, 2),
                          elapsed_s=round(prev-start, 2))))
    if drops or linked < 3 or bool(counts) != (args.expect == 'active'):
        raise SystemExit('Unexpected traffic, inadequate link time or dropped capture frames')
