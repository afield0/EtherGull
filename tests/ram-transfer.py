"""Exercise packet numbering, retry, padding and checksums without USB."""
import binascii
from pathlib import Path
import runpy
import zlib

loader = runpy.run_path(str(Path(__file__).resolve().parents[1]/"scripts/stage-ram.py"))


class Receiver:
    def __init__(self, addr, image):
        self.addr = addr
        self.image = image
        self.retry = True
        self.buffer = bytearray()
        self.pending = b""

    def write(self, data):
        assert not self.pending
        if data.startswith(b"loadx "):
            assert data == f"loadx {self.addr:x}\r".encode()
            self.pending = f"## Ready for binary (xmodem) download to 0x{self.addr:x} at 115200 bps...C".encode()
        elif data == b"\x04":
            self.pending = b"\x06## Total Size\r\n=> "
        elif data.startswith(b"crc32 "):
            assert data == f"crc32 {self.addr:x} {len(self.image):x}\r".encode()
            assert self.image == self.buffer[:len(self.image)]
            assert not any(self.buffer[len(self.image):])
            self.pending = f"crc32 ==> {zlib.crc32(self.image):08x}\r\n=> ".encode()
        else:
            seq = (len(self.buffer)//1024 + 1) % 256
            assert len(data) == 1029 and data[:3] == bytes([2, seq, 255-seq])
            assert binascii.crc_hqx(data[3:], 0) == 0
            if self.retry:
                self.retry = False
                self.pending = b"\x15"
            else:
                self.pending = b"\x06"
                self.buffer.extend(data[3:-2])

    def read(self, count):
        response, self.pending = self.pending[:count], self.pending[count:]
        return response

    def read_until(self, marker):
        return self.read(self.pending.index(marker) + len(marker))


for address, payload in loader["images"]():
    loader["send"](Receiver(address, payload), address, payload)
print("Simulated XMODEM transfer passed")
