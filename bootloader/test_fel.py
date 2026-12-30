# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the host-side FEL sequence without USB or pyserial."""
import hashlib
from pathlib import Path
import struct
import unittest
from unittest.mock import Mock

import fel_test as fel
import linux_handoff
import launch


class TransferTests(unittest.TestCase):
    def setUp(self):
        self.original = bytes(range(256)) * 16
        self.page = bytearray(self.original)
        self.console = Mock()
        self.console.read_until.return_value = fel.BANNER
        self.code = bytes(range(32))
        self.commands = []
        self.corrupt = False
        self.stale = False
        self.block = None

    def command(self, action, address, *args):
        offset = int(address, 16) - 0x48000
        self.assertIn(offset, range(0, len(self.page), 4096))
        block = slice(offset, offset + 4096)
        self.commands.append(action)
        if action == "read":
            self.assertEqual(args[0], "0x1000")
            Path(args[1]).write_bytes(self.page[block])
            return b"Warning: unknown SoC"
        if action == "write":
            self.page[block] = Path(args[0]).read_bytes()
            if self.corrupt and self.commands.count("write") == 1:
                self.page[0] ^= 1
        elif action == "exe":
            self.assertEqual(self.page[:len(self.code)], self.code)
            self.assertEqual(offset, 0)
            self.assertEqual(self.page[-1028:-1024], b"\xa5" * 4)
            self.page[-32:] = bytes(32)
            if self.block is not None:
                self.assertEqual(struct.unpack_from("<I", self.page, 0xbf8)[0], self.block)
                struct.pack_into("<I", self.page, 0xbfc, 0x45470411)
            elif not self.stale:
                struct.pack_into("<I", self.page, len(self.page)-1028,
                                 0x45470400 if len(self.page) == 8192 else 0x45470200)
        else:
            self.fail(action)

    def test_chain(self):
        self.original *= 2
        self.page = bytearray(self.original)
        payload = self.code[-16:]
        dram = bytearray(4096)

        def command(action, address, *args):
            if address == "0x2002c0c":
                self.assertEqual(action, "read")
                Path(args[1]).write_bytes(struct.pack("<I", 1))
            elif address == "0x44000000":
                self.assertEqual(action, "read")
                Path(args[1]).write_bytes(dram)
            else:
                self.command(action, address, *args)
                if action == "exe":
                    nonce, = struct.unpack_from("<I", self.page, 0x1bf8)
                    dram[:len(payload)] = payload
                    struct.pack_into("<II", dram, 0xbf8, nonce, 0x45470500)
                    struct.pack_into("<I", self.page, 0x1bfc, 0x45470600)
                    self.console.read_until.return_value = (
                        f"SRAM calling DRAM\r\nEtherGull stage2 DRAM entry=44000000 sp=44000ff8 "
                        f"nonce={nonce:08x}\r\nDRAM returned to SRAM\r\n").encode()
        fel.run(command, self.console, self.code, payload=payload)
        self.assertEqual(self.commands.count("exe"), 1)
        self.assertEqual(self.page, self.original)
        fel.run(command, None, self.code, payload=payload)
        self.assertEqual(self.page, self.original)
        with self.assertRaisesRegex(RuntimeError, "wrong embedded"):
            fel.run(command, self.console, self.code, payload=b"other")

    def test_sweep933(self):
        self.original *= 2
        self.page = bytearray(self.original)
        payload = self.code[-16:]
        dram = bytearray(4096)
        fail_at = None
        steps = []

        def command(action, address, *args):
            if address in ("0x49bf4", "0x49bfc"):
                offset = int(address,16)-fel.BASE
                if action=="read":
                    Path(args[1]).write_bytes(self.page[offset:offset+int(args[0],16)])
                else:
                    self.page[offset:offset+12] = Path(args[0]).read_bytes()
            elif address=="0x2002c0c":
                Path(args[1]).write_bytes(struct.pack("<I",1))
            elif address=="0x44000000":
                Path(args[1]).write_bytes(dram)
            else:
                self.command(action,address,*args)
                if action=="exe":
                    step, nonce = struct.unpack_from("<II",self.page,0x1bf4)
                    steps.append(step)
                    status = 0x45470422 if not step else 0x45470421
                    if step==fail_at:
                        status = 0x40000010
                    if step==128:
                        status=0x45470600
                        dram[:len(payload)]=payload
                        struct.pack_into("<II",dram,0xbf8,nonce,0x45470500)
                    struct.pack_into("<I",self.page,0x1bfc,status)
        fel.run(command,None,self.code,payload=payload,sweep933=True)
        self.assertEqual(steps,list(range(129)))
        self.assertEqual(self.page,self.original)
        steps.clear()
        fail_at=34
        with self.assertRaisesRegex(RuntimeError, "0x40000010"):
            fel.run(command,None,self.code,payload=payload,sweep933=True)
        self.assertEqual(steps,list(range(35)))
        self.assertEqual(self.page,self.original)

    def test_secondary_interlock(self):
        ram = {0x07050074: bytes(12), 0x07051054: struct.pack('<3I',255,255,255)}

        def read(command, addr, size):
            self.assertEqual(len(ram[addr]), size)
            return ram[addr]

        with unittest.mock.patch.object(fel, 'read_ram', read):
            fel.require_park_free(None)
            fel.require_park_free(None, 1)
            with self.assertRaises(RuntimeError):
                fel.require_park_free(None, 2)
            ram[0x07050074] = struct.pack('<3I',0x44201000,0,0)
            ram[0x07051054] = struct.pack('<3I',0,255,255)
            ram[0x44201fc0] = bytes(24)
            for target in (None, 1, 2):
                with self.assertRaises(RuntimeError):
                    fel.require_park_free(None, target)
            ram[0x44201fc0] = struct.pack('<6I',1,0x80000001,0,0xfffffffe,0x45470101,1)
            fel.require_park_free(None, 2)

    def test_boot_evidence(self):
        line = (b"EtherGull Linux entry=43100000 dtb=43000000\r\n"
                b"[ 0.000000] Kernel command line: earlycon=uart8250,mmio32,0x02600000\n")
        self.assertFalse(launch.reached_login(line))
        self.assertTrue(launch.reached_login(line + b"ethergull login:"))
        for failure in (b"HELLO! BOOT0", b"U-Boot 2023", b"Kernel panic"):
            self.assertFalse(launch.reached_login(line + failure + b"ethergull login:"))

    def test_quiet_nand_evidence(self):
        line = (b"FEL / NAND verified\nEtherGull Linux entry=43100000 dtb=43000000\n"
                b"EtherGull link screen starting at 0.7s\nethergull login:")
        self.assertTrue(launch.reached_login(line, quiet_nand=True))
        self.assertFalse(launch.reached_login(line))
        for bad in (line[5:], line.replace(b"screen", b"missing"), line + b"HELLO! BOOT0",
                    line + b"U-Boot 20", line + b"Kernel panic"):
            self.assertFalse(launch.reached_login(bad, quiet_nand=True))

    def test_peripheral_guard(self):
        regs = {0x02002c0c: 0x10001, 0x03120004: 1, 0x44000bfc: 0x45470500,
                0x0260000c: 3, 0x02003304: 0x1000100}
        def read(command, address, size):
            return struct.pack("<I", regs.get(address, 0))
        launch.preflight(None, read)
        for addr in (0x02002704, 0x02002d0c, 0x0200341c):
            regs[addr] = 0x10001
            with self.assertRaisesRegex(ValueError, "active peripheral"):
                launch.preflight(None, read)
            del regs[addr]

    def test_linux_headers(self):
        kernel = bytes(36) + struct.pack("<III", 0x016f2818, 0, 48)
        tree = struct.pack(">II", 0xd00dfeed, 40) + bytes(32)
        linux_handoff.validate(kernel, tree)
        for k, d in [(kernel+b"x", tree), (kernel, tree[:-1]), (bytes(48), tree),
                     (kernel, bytes(40)), (kernel, tree + bytes(0x40000))]:
            with self.assertRaises(ValueError):
                linux_handoff.validate(k, d)

    def test_stage2(self):
        regs = {0x02002c0c: 0x10001, 0x03120004: 1, 0x03131040: 0, 0x0260000c: 3}
        original = hashlib.shake_128(struct.pack("<I", 0x44000000)).digest(4096)
        self.page = bytearray(original)

        def command(action, address, *args):
            addr = int(address, 16)
            if addr in regs:
                self.assertEqual(action, "read")
                Path(args[1]).write_bytes(struct.pack("<I", regs[addr]))
                return
            self.assertEqual(addr, 0x44000000)
            if action == "read":
                Path(args[1]).write_bytes(self.page)
            elif action == "write":
                self.page[:] = Path(args[0]).read_bytes()
            else:
                self.assertEqual(action, "exe")
                nonce, = struct.unpack_from("<I", self.page, 0xbf8)
                struct.pack_into("<I", self.page, 0xbfc, 0x45470500)
                line = f"EtherGull stage2 DRAM entry=44000000 sp=44000ff8 nonce={nonce:08x}\r\n"
                self.console.read_until.return_value = b"stale" if self.stale else line.encode()

        fel.run(command, self.console, self.code, stage2=True)
        self.assertEqual(self.page, original)
        self.stale = True
        with self.assertRaisesRegex(RuntimeError, "FEL test failed"):
            fel.run(command, self.console, self.code, stage2=True)
        self.assertEqual(self.page, original)
        regs[0x02002c0c] = 1
        with self.assertRaisesRegex(RuntimeError, "prerequisite"):
            fel.run(command, self.console, self.code, stage2=True)

    def test_memtest_block(self):
        self.block = 31
        self.console.readline.side_effect = [b"fill\r\n", b"check\r\n"] * 2 + [b"DDR3 block OK\r\n"]
        fel.run(self.command, self.console, self.code, block=self.block)
        self.assertEqual(self.page, self.original)
        with self.assertRaisesRegex(RuntimeError, "invalid memory block"):
            fel.run(self.command, self.console, self.code, block=32)
        self.assertEqual(self.commands.count("exe"), 1)

    def test_ddr_transfer(self):
        self.original *= 2
        self.page = bytearray(self.original)
        self.code *= 150
        self.console.read_until.return_value = b"DDR3 address test OK\r\n"
        fel.run(self.command, self.console, self.code, ddr=True)
        self.assertEqual(self.page, self.original)
        self.assertEqual(self.commands.count("exe"), 1)

    def test_usb_sweep(self):
        blocks = {}
        def command(action, address, *args):
            addr = int(address, 16)
            path = Path(args[-1])
            self.assertTrue(0x40000000 <= addr <= 0x47f00000)
            if action == "write":
                blocks[addr] = path.read_bytes()
                self.assertEqual(len(blocks[addr]), 1 << 20)
            else:
                self.assertEqual(len(blocks), 128)
                path.write_bytes(blocks[addr])
        fel.usb_sweep(command)
        self.assertNotEqual(blocks[0x40000000], blocks[0x47f00000])

    def test_ddr_usb_readback(self):
        seen = set()

        def command(action, address, size, path):
            self.assertEqual((action, size), ("read", "4"))
            addr = int(address, 16)
            self.assertTrue(0x40000000 <= addr <= 0x47fffffc)
            seen.add(addr)
            Path(path).write_bytes(struct.pack("<I", addr ^ salt))

        salt = 0x55aa55aa
        fel.verify_ddr(command)
        self.assertEqual(len(seen), 27)
        self.assertIn(0x47fffffc, seen)
        salt = 0
        with self.assertRaisesRegex(RuntimeError, "readback failed"):
            fel.verify_ddr(command)

    def test_restore(self):
        fel.run(self.command, self.console, self.code)
        self.assertEqual(self.page, self.original)
        self.assertEqual(self.commands.count("exe"), 1)

    def test_corrupt(self):
        self.corrupt = True
        with self.assertRaisesRegex(RuntimeError, "upload mismatch"):
            fel.run(self.command, self.console, self.code)
        self.assertNotIn("exe", self.commands)
        self.assertEqual(self.page, self.original)

    def test_require_both_signals(self):
        for self.stale in (True, False):
            self.console.read_until.return_value = fel.BANNER if self.stale else b""
            with self.assertRaisesRegex(RuntimeError, "FEL test failed"):
                fel.run(self.command, self.console, self.code)
            self.assertEqual(self.page, self.original)

    def test_reject_full_image(self):
        with self.assertRaisesRegex(RuntimeError, "invalid FEL"):
            fel.run(self.command, self.console, bytes(65536))
        self.assertFalse(self.commands)


if __name__ == "__main__":
    unittest.main()
