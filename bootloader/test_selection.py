#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise production selection code with real bundles and synthetic UBI pages."""
import ctypes as c
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib

here = Path(__file__).resolve().parent
build = here.parent / "build"
dev = (build / "EGDEV.BIN").read_bytes()
installed = (build / "ethergull-nand.bin").read_bytes()
kernel = (build.parent / "out/zImage").read_bytes()
leb = 126976
scratch = c.create_string_buffer(80*leb+2176)
dt = c.create_string_buffer(0x40000)
z = c.create_string_buffer(0xb00000)

# Keep all storage fully simulated. Compile the same C functions as permanent.bin.
with tempfile.TemporaryDirectory() as tmp:
    stub = Path(tmp) / "stubs.c"
    stub.write_text("""
#include "selection.h"
#include <string.h>
static const byte *card;
static int len, calls;
static int (*reader)(word, byte *);
int sd_override(byte *p) { if (len) memcpy(p,card,len); return len; }
int nand_bundle(byte *p) { ++calls; return read_ubi(p,reader); }
int test(byte *s, byte *d, byte *z, const byte *data, int size, int (*read)(word,byte *)) {
    card=data; len=size; reader=read; calls=0;
    int r=select_kernel(s,d,z);
    return r+10*calls;
}
""")
    lib = Path(tmp) / "mock.so"
    extra = ["-DPINNED_ANDROID", "-I", build/"bootloader", here/"compat.c"] if len(sys.argv)>1 else []
    subprocess.run(["cc", *extra, "-I", here, "-Werror", "-Wall", "-O2", "-fPIC", "-shared",
                    here/"selection.c", stub, "-o", lib], check=True)
    mock = c.CDLL(str(lib))

def header(magic, index):
    h = bytearray(64)
    h[:5] = magic + b"\x01"
    if magic == b"UBI#":
        struct.pack_into(">II", h, 16, 2048, 4096)
    else:
        h[5] = 1
        struct.pack_into(">II", h, 8, 4, index)
    struct.pack_into(">I", h, 60, zlib.crc32(h[:60]) ^ 0xffffffff)
    return bytes(h)

def exercise(sd, expected, fault="", volume=installed, expected_kernel=kernel):
    @c.CFUNCTYPE(c.c_int, c.c_uint, c.c_void_p)
    def page(number, ptr):
        peb, offset = divmod(number, 64)
        # Deliberately reverse physical order and leave holes.
        if peb % 2 or not 100 <= peb <= 258:
            return 1
        index = (258-peb)//2
        if fault == "missing" and index == 3:
            return 1
        if fault == "duplicate" and index == 3:
            index = 2
        if offset == 0:
            data = header(b"UBI#", index)
        elif offset == 1:
            data = header(b"UBI!", index)
            if fault == "vid" and index == 1:
                data = data[:-1] + bytes([data[-1]^1])
        else:
            pos = index*leb + (offset-2)*2048
            data = volume[pos:pos+2048]
            if fault == "data" and pos == 4096:
                data = bytes([data[0]^1])+data[1:]
        c.memmove(ptr, data.ljust(2176,b"\xff"), 2176)
        if fault == "bad" and index == 0 and offset == 0:
            c.memset(ptr+2048,0,1)
        return 0
    c.memset(z, 0, len(z))
    result = mock.test(scratch, dt, z, sd, len(sd), page)
    assert result == expected, (result, expected, fault)
    if result in (1,12):
        assert z[:len(expected_kernel)] == expected_kernel
        name = "dev.dtb" if result == 1 else "nand.dtb"
        tree = (build/"bootloader"/name).read_bytes()
        if result == 12 and expected_kernel != kernel:
            tree = tree.replace(b"maxcpus=4 ", b"maxcpus=1 ")
            assert b"maxcpus=1 " in tree
        else:
            assert b"maxcpus=4 " in tree
        assert dt[:len(tree)] == tree
        assert (b"ethergull_source=nand-sd\0" if result == 1 else b"ethergull_source=nand\0") in tree
    else:
        assert z[:48] == bytes(48)

exercise(dev, 1)
for sd in (b"", b"mode=silent", dev[:-1], dev[:-1]+bytes([dev[-1]^1]), installed):
    exercise(sd, 12)
for problem in ("bad", "duplicate", "vid", "missing", "data"):
    exercise(b"", 10, problem)
print("Verified SD preference, NAND fallback and rejection of corrupt or ambiguous images")

for filename in sys.argv[1:]:
    blob = Path(filename).read_bytes()
    size, = struct.unpack_from("<I", blob, 8)
    exercise(b"", 12, volume=blob, expected_kernel=blob[2048:2048+size])
    exercise(dev, 1, volume=blob)
    exercise(b"", 10, "data", volume=blob)
    print("Pinned Android fallback, override and corruption tests passed", filename)
