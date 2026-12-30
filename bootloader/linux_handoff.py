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
# The vendor L3 partition probe issues an unconditional monitor call even
# without PSCI or OP-TEE nodes. FEL boots have no resident monitor.
ARGS = (
    "earlycon=uart8250,mmio32,0x02600000 console=ttyAS0,115200 clk_ignore_unused "
    "rdinit=/init mem=128M cma=8M loglevel=7 maxcpus=4 cpuidle.off=1 cpufreq.off=1 "
    "initcall_blacklist=sunxi_l3_cache_partition_init"
)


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


def prepare(source="fel", *, quiet_nand=True):
    filenames = {"fel":"fel.dtb", "sd":"linux.dtb", "nand":"nand.dtb",
                 "nand-sd":"dev.dtb", "fel-sd":"felsd.dtb"}
    args = ARGS + " ethergull_source=" + source
    # Keep verbose evidence for the FEL diagnostic routes.
    if source in ("sd", "nand-sd") or (source == "nand" and quiet_nand):
        args = args.replace("loglevel=7 ", "loglevel=4 ")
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
        # With auto_print enabled the MMC driver stops the console during
        # power-up and can route UART0 to the card slot. Keep PB9/PB10.
        put("-t s", "/soc@3000000/auto_print@54321", "status", "disabled")
        put("-r", "/psci", "/firmware/optee", "/cpus/idle-states")
        put("-d", "/__symbols__", "CPU_SLEEP", "CLUSTER_SLEEP")
        for index in range(4):
            cpu = f"/cpus/cpu@{index}"
            put("-d", cpu, "cpu-idle-states")
            put("-t s", cpu, "enable-method", "ethergull,t153-smp")
            put("-t s", cpu, "status", "okay")
            check(get(cpu, "enable-method") == "ethergull,t153-smp" and
                  get(cpu, "status") == "okay", f"bad CPU configuration: {cpu}")
        # Direct boot has no firmware to synchronize the virtual counters.
        check(get("/timer_arch", "compatible") == "arm,armv7-timer", "unexpected timer")
        prop = "arm,cpu-registers-not-fw-configured"
        put("", "/timer_arch", prop)
        check(get("/timer_arch", prop) == "", "physical timer property missing")
        put("-p -t s", "/chosen", "bootargs", args)
        check(get("/chosen", "bootargs") == args, "bootargs missing")
        check("psci" not in get("/").splitlines(), "PSCI still present")
        check("optee" not in get("/firmware").splitlines(), "OP-TEE still present")
        tree = path.read_bytes()
        validate(kernel, tree)
        path.replace(out / filenames[source])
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
    cli.add_argument("--source", choices=["sd","nand","nand-sd","fel","fel-sd"], default="sd")
    args = cli.parse_args()
    images = prepare(args.source)
    if args.rehearse:
        rehearse(args.rehearse.read_bytes(), images)
