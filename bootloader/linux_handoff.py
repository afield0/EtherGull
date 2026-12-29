#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare a standalone Lume DTB and ARM Linux register plan. Never jump."""
import argparse
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DTB = 0x43000000
KERNEL = 0x43100000
LIMIT = 0x43c00000
ARGS = "console=ttyAS0,115200 clk_ignore_unused rdinit=/init mem=128M cma=8M loglevel=7 maxcpus=1 cpuidle.off=1"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def validate(kernel, tree):
    check(48 <= len(kernel) <= LIMIT - KERNEL, "zImage outside staging window")
    magic, start, end = struct.unpack_from("<III", kernel, 36)
    check((magic, start, end) == (0x016f2818, 0, len(kernel)), "unexpected ARM zImage header")
    check(40 <= len(tree) <= 0x40000, "DTB outside staging window")
    check(struct.unpack_from(">II", tree) == (0xd00dfeed, len(tree)), "invalid DTB header")


def tool(name):
    local = ROOT / "build/deps/usr/bin" / name
    return str(local) if local.is_file() else shutil.which(name) or name


def prepare():
    # Reuse the existing RAM boot manifest verification and staging bounds.
    stage = runpy.run_path(str(ROOT / "scripts/stage-ram.py"))
    (dt_addr, tree), (kernel_addr, kernel) = stage["images"]()
    check((dt_addr, kernel_addr) == (DTB, KERNEL), "RAM staging map changed")
    validate(kernel, tree)
    out = ROOT / "build/bootloader"
    out.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        path = Path(tmp) / "linux.dtb"
        path.write_bytes(tree)

        def get(node, prop=None, kind="s"):
            args = ["-l", path, node] if prop is None else ["-t", kind, path, node, prop]
            return subprocess.check_output([tool("fdtget"), *args], text=True).strip()

        def put(option, *args):
            subprocess.run([tool("fdtput"), *option.split(), path, *args], check=True)

        check(get("/", "model") == "Luckfox Lume", "unexpected board")
        check(get("/memory@40000000", "reg", "x") == "0 40000000 0 8000000", "unexpected RAM")
        for name in get("/reserved-memory").splitlines():
            node = "/reserved-memory/" + name
            hi, addr, size_hi, size = (int(x, 16) for x in get(node, "reg", "x").split())
            check(not hi and not size_hi and (addr >= LIMIT or addr + size <= DTB),
                  f"reservation conflicts with Linux staging window: {node}")

        # Direct FEL boot has no resident PSCI monitor or OP-TEE firmware.
        put("-r", "/psci", "/firmware/optee", "/cpus/idle-states")
        put("-d", "/__symbols__", "CPU_SLEEP", "CLUSTER_SLEEP")
        for index in range(4):
            cpu = f"/cpus/cpu@{index}"
            put("-d", cpu, "enable-method", "cpu-idle-states")
            if index:
                put("-t s", cpu, "status", "disabled")
        put("-p -t s", "/chosen", "bootargs", ARGS)
        check(get("/chosen", "bootargs") == ARGS, "bootargs missing")
        check("psci" not in get("/").splitlines(), "PSCI still present")
        check("optee" not in get("/firmware").splitlines(), "OP-TEE still present")
        tree = path.read_bytes()
        validate(kernel, tree)
        path.replace(out / "linux.dtb")
    print(f"ARM boot plan: r0=0 r1=0xffffffff r2={DTB:#x} pc={KERNEL:#x}")
    return ((DTB, tree), (KERNEL, kernel))


def stage_linux(command, read_ram):
    for base, data in prepare():
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "chunk.bin"
            for offset in range(0, len(data), 1 << 20):
                chunk = data[offset:offset + (1 << 20)]
                path.write_bytes(chunk)
                command("write", hex(base + offset), str(path))
                check(read_ram(command, base + offset, len(chunk)) == chunk,
                      f"USB mismatch at {base+offset:#x}")
        print(f"Verified {len(data)} bytes at {base:#x}", flush=True)


def rehearse(code, images):
    """Stop before fetching the first instruction of the real zImage."""
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
    from unicorn.arm_const import (UC_ARM_REG_CPSR, UC_ARM_REG_PC, UC_ARM_REG_R0,
                                   UC_ARM_REG_R1, UC_ARM_REG_R2)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(0x40000000, 0x8000000)
    for address, data in images:
        cpu.mem_write(address, data)
    entry = 0x44000000
    cpu.mem_write(entry, code)
    cpu.reg_write(UC_ARM_REG_CPSR, 0x1f)
    cpu.reg_write(UC_ARM_REG_R0, KERNEL)
    cpu.reg_write(UC_ARM_REG_R1, DTB)
    cpu.emu_start(entry, KERNEL, count=64)
    regs = [cpu.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_PC)]
    check(regs == [0, 0xffffffff, DTB, KERNEL], "bad Linux register handoff")
    check(cpu.reg_read(UC_ARM_REG_CPSR) & 0xff == 0xd3, "expected masked ARM SVC mode")
    print("Rehearsal passed. Stopped at zImage entry with IRQ and FIQ masked.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--rehearse", type=Path)
    args = cli.parse_args()
    images = prepare()
    if args.rehearse:
        rehearse(args.rehearse.read_bytes(), images)
