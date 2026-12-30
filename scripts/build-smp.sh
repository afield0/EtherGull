#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Prepare a verified FEL launch of the standard OS build.
set -euo pipefail
cd "$(dirname "$0")/.."
grep -qw lume_boot_secondary build/kernel/System.map
make -s -C bootloader ../build/bootloader/launch.bin
python3 -B bootloader/smp_boot.py
