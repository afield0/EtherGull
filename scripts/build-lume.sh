#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Build the upstream Lume system. Only regular files are produced.
set -euo pipefail
cd "$(dirname "$0")/.."
if (( $# )); then
    echo "Usage: $0 (for the optional 5.10 image use scripts/build-legacy.sh)" >&2
    exit 2
fi
export PATH="$PATH:/usr/sbin"
for tool in lz4 dtc fdtget fdtput sfdisk mkfs.vfat fsck.vfat mcopy mtype riscv64-unknown-elf-gcc riscv64-unknown-elf-objcopy; do
    command -v "$tool" >/dev/null || { echo "Missing build tool: $tool" >&2; exit 1; }
done
scripts/build-userspace.sh
make -C bootloader verify lab-clocks cpu-clock
scripts/build-lab-kernel.sh
scripts/build-standalone-sd.sh --splash
make -C bootloader upstream-nand
sha256sum -c build/ethergull-splash-sd.img.sha256
(cd build && sha256sum splash/ddr-card.bin upstream-nand/ddr-selector.bin \
    upstream/images/fast/{zImage,lume.dtb,sd.dtb,nand.dtb,EGLAB.BIN,nand-candidate.bin} \
    ethergull-splash-sd.img > SHA256SUMS-6.18)
