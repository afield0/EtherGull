#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Test the actual linked image, including the bytes executed at reset."""
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

import image

directory, nm, objcopy = sys.argv[1:4]
emulate = "--emulate" in sys.argv[4:]
base = 0x40000
elf = Path(directory) / "stage1.elf"
raw = elf.with_suffix(".raw").read_bytes()
packed = elf.with_suffix(".bin").read_bytes()
symbols = {name: int(addr, 16) for addr, _, name in
           (line.split() for line in subprocess.check_output(
               [nm, "--defined-only", elf], text=True).splitlines())}


uart = 0x02600000
banner = b"EtherGull stage1 UART0 OK\r\n"


def console(cpu, lsr=0x60, lcr=3):
    from unicorn import UC_HOOK_MEM_WRITE

    cpu.mem_map(uart, 4096)
    cpu.mem_write(uart + 12, struct.pack("<I", lcr))
    cpu.mem_write(uart + 20, struct.pack("<I", lsr))
    tx = bytearray()
    config = []

    def write(cpu, access, addr, size, value, data):
        if addr == uart and not cpu.mem_read(uart + 12, 1)[0] & 0x80:
            tx.append(value)
        else:
            config.append((addr - uart, value))

    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=uart, end=uart + 4095)
    return tx, config


class ImageTests(unittest.TestCase):
    def test_header(self):
        self.assertEqual(len(packed), 65536)
        self.assertEqual(packed[:12], bytes.fromhex("be0200ea") + b"eGON.BT0")
        self.assertEqual(packed[16:48], struct.pack(
            "<7I4s", 65536, 48, 0, base, base, 0, 0, b"4.0\0"))
        self.assertEqual(packed[48:0xb00], bytes(0xb00 - 48))
        self.assertEqual(symbols["image_start"], base)
        self.assertEqual(symbols["reset"], base + 0xb00)
        self.assertFalse(subprocess.check_output([nm, "-u", elf]).strip())

    def test_code_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = Path(tmp) / "code"
            subprocess.run([objcopy, "-O", "binary", "-j", ".text", elf, text], check=True)
            code = text.read_bytes()
        self.assertGreater(len(code), 4)
        self.assertEqual(packed[0xb00:0xb00+len(code)], code)
        self.assertEqual(raw[16:], packed[16:len(raw)])
        self.assertFalse(any(packed[len(raw):]))

    def test_checksum(self):
        words = list(struct.unpack("<16384I", packed))
        expected, words[3] = words[3], 0x5f0a6c39
        self.assertEqual(sum(words) % (1 << 32), expected)

    def test_reject_invalid_layout(self):
        for bad in (raw[0xb00:], raw[:0xb00], raw + bytes(65536),
                    bytes.fromhex("0a0000ea") + raw[4:], packed):
            with self.assertRaises(ValueError):
                image.pack(bad)

    def test_reject_corruption(self):
        for offset in (0, 4, 12, 16, 32, 48, 0xb00, 65535):
            damaged = bytearray(packed)
            damaged[offset] ^= 1
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                image.verify(damaged)
        with self.assertRaises(ValueError):
            image.verify(packed[:-1])

    def test_fel_layout(self):
        binary = Path(directory) / "fel.bin"
        self.assertTrue(0 < binary.stat().st_size <= 0xbfc)
        table = subprocess.check_output([nm, "--defined-only", binary.with_suffix(".elf")],
                                        text=True)
        self.assertIn("00048000 T fel_entry", table)
        self.assertIn("00048bfc B stage_status", table)
        self.assertRegex(table, r"00049000 [AT] stack_top")

    def test_selected_preflight(self):
        from launch import preflight
        regs = {0x02002c0c: 0x10001, 0x03120004: 1, 0x44000bfc: 0x45470500,
                0x0260000c: 3, 0x02003304: 0x01000100, 0x02002d0c: 0x10001,
                0x04020000: 0xa0000000, 0x04020018: 0x2351}

        def read(command, addr, size):
            return struct.pack("<I", regs.get(addr, 0))

        preflight(None, read, selected=True)
        with self.assertRaises(ValueError):
            preflight(None, read)
        for addr, bit in [(0x04020000, 5), (0x04020018, 31), (0x02002d1c, 0)]:
            regs[addr] = regs.get(addr, 0) | (1 << bit)
            with self.assertRaises(ValueError):
                preflight(None, read, selected=True)
            regs[addr] &= ~(1 << bit)

    @unittest.skipUnless(emulate, "make emulate requires Python unicorn")
    def test_launch(self):
        from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
        from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_CPSR,
                                       UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)
        start, dtb, kernel = 0x44001000, 0x43000000, 0x43100000
        for valid in (False, True):
            cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
            tx, _ = console(cpu)
            cpu.mem_map(start-4096, 8192)
            cpu.mem_map(dtb, 4096)
            cpu.mem_map(kernel, 4096)
            cpu.mem_map(0x02003000, 4096)
            cpu.mem_write(0x02003304, struct.pack("<I", 0x01000100))
            cpu.mem_write(start, (Path(directory) / "launch.bin").read_bytes())
            cpu.mem_write(0x44000bfc, struct.pack("<I", 0x45470500))
            cpu.mem_write(kernel+36, struct.pack("<III", 0x016f2818, 0, 9028696))
            cpu.mem_write(dtb, struct.pack(">I", 0xd00dfeed if valid else 0))
            cpu.reg_write(UC_ARM_REG_LR, start+4096)
            stop = kernel if valid else start+4096
            cpu.emu_start(start, stop, count=10000)
            self.assertEqual(cpu.reg_read(UC_ARM_REG_PC), stop)
            self.assertEqual(cpu.mem_read(0x02003304, 4),
                             struct.pack("<I", 0x100 if valid else 0x01000100))
            if valid:
                self.assertEqual(cpu.reg_read(UC_ARM_REG_CPSR) & 0xff, 0xd3)
                regs = [cpu.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)]
                self.assertEqual(regs, [0, 0xffffffff, dtb])
                self.assertIn(b"EtherGull Linux entry=", tx)
            else:
                self.assertEqual(tx, b"")

    @unittest.skipUnless(emulate, "make emulate requires Python unicorn")
    def test_stage2(self):
        from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
        from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP,
                                       UC_ARM_REG_R4, UC_ARM_REG_R11, UC_ARM_REG_CPSR)

        address = 0x44000000
        code = (Path(directory) / "stage2.bin").read_bytes()
        self.assertTrue(0 < len(code) <= 0xbf8)
        for lcr, status in [(3, 0x45470500), (0x83, 0x45470502)]:
            cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
            cpu.mem_map(address, 4096)
            cpu.mem_write(address, code.ljust(4096, b"\xa5"))
            cpu.mem_write(address+0xbf8, struct.pack("<I", 0x0123abcd))
            tx, config = console(cpu, lcr=lcr)
            cpu.reg_write(UC_ARM_REG_CPSR, 0xd3)
            cpu.reg_write(UC_ARM_REG_LR, address + 4096)
            saved = {reg: 0x12340000 + reg for reg in range(UC_ARM_REG_R4, UC_ARM_REG_R11 + 1)}
            saved[UC_ARM_REG_SP] = 0x68000
            for reg, value in saved.items():
                cpu.reg_write(reg, value)
            cpu.emu_start(address, address + 4096, count=10000)
            self.assertEqual(cpu.reg_read(UC_ARM_REG_PC), address + 4096)
            self.assertEqual(cpu.reg_read(UC_ARM_REG_CPSR) & 0xff, 0xd3)
            for reg, value in saved.items():
                self.assertEqual(cpu.reg_read(reg), value)
            self.assertEqual(cpu.mem_read(address+0xbfc, 4), struct.pack("<I", status))
            self.assertEqual(config, [])
            line = b"EtherGull stage2 DRAM entry=44000000 sp=44000ff8 nonce=0123abcd\r\n"
            self.assertEqual(tx, line if lcr == 3 else b"")

    @unittest.skipUnless(emulate, "make emulate requires Python unicorn")
    def test_memtest(self):
        from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
        from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC

        cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        tx, _ = console(cpu)
        cpu.mem_map(0x48000, 4096)
        cpu.mem_map(0x02002000, 4096)
        cpu.mem_map(0x03120000, 0x12000)
        cpu.mem_map(0x40000000, 0x8000000)
        cpu.mem_write(0x48000, (Path(directory) / "memtest.bin").read_bytes())
        cpu.mem_write(0x02002c0c, struct.pack("<I", 0x10001))
        cpu.mem_write(0x03120004, struct.pack("<I", 1))
        for block in [-1, 32, *range(32)]:
            if block == 32:
                for addr in (0x40000000, 0x47fffffc):
                    cpu.mem_write(addr, struct.pack("<I", addr ^ 0x55aa55aa))
            cpu.mem_write(0x48bf8, struct.pack("<I", max(0, block)))
            cpu.reg_write(UC_ARM_REG_LR, 0x49000)
            cpu.emu_start(0x48000, 0x49000, timeout=5000000)
            self.assertEqual(cpu.reg_read(UC_ARM_REG_PC), 0x49000)
            valid = 0 <= block < 32
            self.assertEqual(cpu.mem_read(0x48bfc, 4), struct.pack("<I", 0x45470410 + valid))
            if block == -1:
                self.assertEqual(cpu.mem_read(0x40000000, 4), bytes(4))
        self.assertEqual(tx.count(b"DDR3 block OK\r\n"), 32)
        for addr in (0x40000000, 0x43210000, 0x47fffffc):
            value = (((addr >> 2) * 0x9e3779b1) ^ 0x55aa55aa) & 0xffffffff
            self.assertEqual(cpu.mem_read(addr, 4), struct.pack("<I", value))

    @unittest.skipUnless(emulate, "make emulate requires Python unicorn")
    def test_ddr(self):
        self.exercise_ddr("ddr.bin")

    @unittest.skipUnless(emulate, "make emulate requires Python unicorn")
    def test_chain(self):
        self.exercise_ddr("chain.bin")

    @unittest.skipUnless(emulate, "make emulate requires Python unicorn")
    def test_chain933(self):
        self.exercise_ddr("chain933.bin")

    def exercise_ddr(self, name):
        from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ
        from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP

        code = (Path(directory) / name).read_bytes()
        self.assertLessEqual(len(code), 0x1bfc)
        for failure in (0, 2, 3, 4, 5, 6, "retry"):
            with self.subTest(failure=failure):
                cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
                cpu.mem_map(0x48000, 8192)
                cpu.mem_write(0x48000, code)
                cpu.mem_map(0x02002000, 4096)
                cpu.mem_map(0x03000000, 4096)
                cpu.mem_map(0x07010000, 4096)
                cpu.mem_map(0x07090000, 4096)
                cpu.mem_map(0x03110000, 0x28000)
                cpu.mem_map(0x03604000, 4096)
                cpu.mem_map(0x03606000, 4096)
                tx, _ = console(cpu, lcr=0)
                if failure in (0, 6, "retry"):
                    cpu.mem_map(0x40000000, 0x8000000)
                def put(addr, value):
                    cpu.mem_write(addr, struct.pack("<I", value))
                rtc = 0 if not failure else 0x12345ffb
                put(0x070901f4, rtc)
                put(0x49bf8, 0x1234abcd)
                put(0x02002c0c, 1)
                put(0x020020a0, 0xb8216310)
                put(0x03120324, int(failure != 3))
                put(0x031201bc, int(failure != 4))
                put(0x03120004, 1)

                def respond(cpu, access, addr, size, val, data):
                    word = int.from_bytes(cpu.mem_read(addr, 4), "little")
                    if addr == 0x3130000 and not word & 0x80000000:
                        put(addr, word & ~0x10000000)
                    if (addr == 0x3130000 and failure != 2 and word & 0xa0000000 == 0xa0000000
                            and (failure != "retry" or word & 0x08000000)):
                        put(addr, word | 0x10000000)
                    if addr == 0x3120010:
                        put(addr, word & 0x7fffffff)
                    if addr == 0x3131034 and failure != 5 and word & 0x1000000:
                        put(addr, word | 0x80000000)
                    if addr == 0x47fffffc and failure == 6:
                        put(addr, 0)

                for reg, skip in [(0x3130000, 2), (0x3120010, -1), (0x3131034, 5),
                                  (0x47fffffc, 0)]:
                    if failure != skip:
                        cpu.hook_add(UC_HOOK_MEM_READ, respond, begin=reg, end=reg+3)
                cpu.reg_write(UC_ARM_REG_LR, 0x4a000)
                cpu.reg_write(UC_ARM_REG_SP, 0x68000)
                cpu.emu_start(0x48000, 0x4a000, count=40000000)
                if name=="chain933.bin" and failure in (0, "retry"):
                    self.assertEqual(cpu.mem_read(0x49bfc,4),struct.pack("<I",0x45470422))
                    self.assertEqual(tx.count(b"DDR3 address test OK"),2)
                    for addr, value in ((0x3130004,0x600004d0),(0x313001c,0x88000000),
                                        (0x3120100,0x0e181f12),(0x3120064,0x003800a4)):
                        self.assertEqual(cpu.mem_read(addr,4),struct.pack("<I",value))
                    def block(step, status):
                        put(0x49bf4,step)
                        cpu.reg_write(UC_ARM_REG_LR,0x4a000)
                        cpu.emu_start(0x48000,0x4a000,count=30000000)
                        self.assertEqual(cpu.mem_read(0x49bfc,4),struct.pack("<I",status))
                    block(129,0x45470420)
                    block(1,0x45470421)
                    block(33,0x45470421)
                    put(0x40000100,0)
                    block(33,0x40000100)
                    block(96,0x45470421)
                    block(128,0x45470600)
                self.assertEqual(cpu.reg_read(UC_ARM_REG_PC), 0x4a000)
                self.assertEqual(cpu.reg_read(UC_ARM_REG_SP), 0x68000)
                self.assertEqual(cpu.mem_read(0x070901f4, 4), struct.pack("<I", (rtc & ~0xff1) | 0xb4))
                self.assertEqual(tx.count(b"DDR PLL timeout"), {2: 2, "retry": 2 if name=="chain933.bin" else 1}.get(failure, 0))
                if failure == "retry":
                    failure = 0
                status = 0x45470400 | failure
                if name in ("chain.bin","chain933.bin") and not failure:
                    status = 0x45470600
                    payload = (Path(directory) / "stage2.bin").read_bytes()
                    self.assertTrue(code.endswith(payload))
                    self.assertEqual(cpu.mem_read(0x44000000, len(payload)), payload)
                    self.assertEqual(cpu.mem_read(0x44000bf8, 8), struct.pack("<II", 0x1234abcd, 0x45470500))
                    self.assertTrue(tx.endswith(b"SRAM calling DRAM\r\nEtherGull stage2 DRAM "
                                                b"entry=44000000 sp=44000ff8 nonce=1234abcd\r\n"
                                                b"DRAM returned to SRAM\r\n"), tx)
                else:
                    self.assertNotIn(b"SRAM calling DRAM", tx)
                self.assertEqual(cpu.mem_read(0x49bfc, 4), struct.pack("<I", status))
                self.assertEqual(b"DDR3 address test OK\r\n" in tx, failure == 0)

    @unittest.skipUnless(emulate, "make emulate requires Python unicorn")
    def test_fel_return(self):
        from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
        from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP,
                                       UC_ARM_REG_R4, UC_ARM_REG_R11, UC_ARM_REG_CPSR)

        for lsr, result, output in ((0x60, 0, banner), (0, 2, b""), (0x20, 3, banner)):
            with self.subTest(result=result):
                cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
                cpu.mem_map(0x48000, 4096)
                cpu.mem_write(0x48000, b"\xa5" * 4096)
                cpu.mem_write(0x48000, (Path(directory) / "fel.bin").read_bytes())
                cpu.mem_map(0x03604000, 4096)
                cpu.mem_map(0x02002000, 4096)
                tx, config = console(cpu, lsr, 0)
                cpu.reg_write(UC_ARM_REG_CPSR, 0xd3)
                cpu.reg_write(UC_ARM_REG_LR, 0x49000)
                saved = {reg: 0x12340000 + reg for reg in range(UC_ARM_REG_R4, UC_ARM_REG_R11 + 1)}
                saved[UC_ARM_REG_SP] = 0x47000
                for reg, value in saved.items():
                    cpu.reg_write(reg, value)
                cpu.emu_start(0x48000, 0x49000, count=1500000)
                self.assertEqual(cpu.reg_read(UC_ARM_REG_PC), 0x49000)
                self.assertEqual(cpu.reg_read(UC_ARM_REG_CPSR) & 0xff, 0xd3)
                for reg, value in saved.items():
                    self.assertEqual(cpu.reg_read(reg), value)
                self.assertEqual(cpu.mem_read(0x48bfc, 4), struct.pack("<I", 0x45470200 | result))
                self.assertIn((0, 13), config)
                self.assertEqual(tx, output)

    @unittest.skipUnless(emulate, "make emulate requires Python unicorn")
    def test_probe(self):
        from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
        from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_R0

        code = (Path(directory) / "probe.bin").read_bytes()
        for address in (0x50000, 0x43000000):
            for lcr, lsr, status, output in ((3, 0x60, 0, banner), (0x83, 0x60, 1, b""),
                                              (3, 0, 2, b""), (3, 0x20, 3, banner)):
                with self.subTest(address=address, status=status):
                    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
                    cpu.mem_map(address, 4096)
                    cpu.mem_write(address, code)
                    tx, config = console(cpu, lsr, lcr)
                    cpu.reg_write(UC_ARM_REG_LR, address + 3072)
                    cpu.reg_write(UC_ARM_REG_SP, 0x44000000)
                    cpu.emu_start(address, address + 3072, count=1500000)
                    self.assertEqual(cpu.reg_read(UC_ARM_REG_PC), address + 3072)
                    self.assertEqual(cpu.reg_read(UC_ARM_REG_SP), 0x44000000)
                    self.assertEqual(cpu.reg_read(UC_ARM_REG_R0), status)
                    self.assertEqual(config, [])
                    self.assertEqual(tx, output)

    @unittest.skipUnless(emulate, "make emulate requires Python unicorn")
    def test_arm_startup(self):
        from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
        from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_PC, UC_ARM_REG_SP

        cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        cpu.mem_map(base, 65536)
        cpu.mem_write(base, packed)
        # Don't let image padding or the emulator's reset state hide startup bugs.
        cpu.mem_write(symbols["bss_start"], b"\xa5" * (symbols["bss_end"] - symbols["bss_start"]))
        cpu.reg_write(UC_ARM_REG_CPSR, 0x1f)  # System mode, interrupts enabled
        tx, config = console(cpu, lcr=0)
        cpu.mem_map(0x03604000, 4096)
        cpu.mem_map(0x02002000, 4096)
        fields = [(0x03604104, 0xff0, 0x220), (0x03604130, 15 << 18, 5 << 18),
                  (0x02002538, 0x0700001f, 0), (0x02002e00, 0x10001, 0x10001)]
        for addr, mask, value in fields:
            cpu.mem_write(addr, struct.pack("<I", 0xaaaaaaaa ^ value))
        cpu.emu_start(base, symbols["stopped"], count=4096)
        for addr, mask, value in fields:
            self.assertEqual(cpu.mem_read(addr, 4), struct.pack("<I", (0xaaaaaaaa & ~mask) | value))
        self.assertEqual(config, [(12, 3), (4, 0), (12, 0x83), (0, 13), (4, 0), (12, 3)])
        self.assertEqual(tx, banner)
        self.assertEqual(cpu.reg_read(UC_ARM_REG_PC), symbols["stopped"])
        self.assertEqual(cpu.reg_read(UC_ARM_REG_CPSR) & 0xdf, 0xd3)
        self.assertEqual(cpu.reg_read(UC_ARM_REG_SP), base + 65536)
        self.assertEqual(cpu.mem_read(symbols["stage_status"], 4), struct.pack("<I", 0x45470200))


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=2)
