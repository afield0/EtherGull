# SPDX-License-Identifier: GPL-2.0-only
"""Short-lived discovery and HTTP fixtures for the isolated bench namespace."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from pathlib import Path
import socket
import struct
import sys
import time


def advertisements(mac):
    name, port = b'EtherGull-Lab', b'Gi0/2'
    gateway = socket.inet_aton('192.0.2.1')
    vlan = struct.pack('!H', 42)

    def ll(tag, data):
        return struct.pack('!H', tag << 9 | len(data)) + data

    lldp = (ll(1, b'\x04'+mac) + ll(2, b'\x05'+port) + ll(3, b'\0\x0f') +
            ll(5, name) + ll(8, b'\x05\x01'+gateway+b'\x02\0\0\0\x02\0') +
            ll(127, bytes.fromhex('0080c201')+vlan) + ll(0, b''))

    def cd(tag, data):
        return struct.pack('!HH', tag, len(data)+4) + data

    cdp = (b'\x02\x0f\0\0' + cd(1, name) + cd(3, port) + cd(10, vlan) +
           cd(22, bytes.fromhex('000000010101cc0004')+gateway))
    padded = cdp + bytes(len(cdp) % 2)
    checksum = 65535 - sum(n for n, in struct.iter_unpack('!H', padded)) % 65535
    snap = bytes.fromhex('aaaa0300000c2000') + cdp[:2] + struct.pack('!H', checksum) + cdp[4:]
    return (bytes.fromhex('0180c200000e') + mac + b'\x88\xcc' + lldp,
            bytes.fromhex('01000ccccccc') + mac + struct.pack('!H', len(snap)) + snap)


class Probe(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != '/connecttest.txt':
            self.send_error(404)
            return
        if self.server.portal:
            self.send_response(302)
            self.send_header('Location', '/lab')
            self.end_headers()
        else:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'Microsoft Connect Test')


def serve(dev, mode, seconds):
    if {name for _, name in socket.if_nameindex()} != {'lo', dev}:
        raise SystemExit('Expected only loopback and one isolated Ethernet interface')
    address = Path('/sys/class/net', dev, 'address').read_text().strip()
    frames = advertisements(bytes.fromhex(address.replace(':', '')))
    with socket.socket(socket.AF_PACKET, socket.SOCK_RAW) as sender, HTTPServer(('192.0.2.1', 80), Probe) as http:
        sender.bind((dev, 0))
        http.portal = mode == 'portal'
        http.timeout = 0.5
        os.setgroups([])
        os.setgid(65534)
        os.setuid(65534)
        end = time.monotonic()+seconds
        next_ad = 0
        while time.monotonic() < end:
            if time.monotonic() >= next_ad:
                for frame in frames:
                    sender.send(frame)
                next_ad = time.monotonic()+3
            http.handle_request()


if __name__ == '__main__':
    serve(sys.argv[1], sys.argv[2], int(sys.argv[3]))
