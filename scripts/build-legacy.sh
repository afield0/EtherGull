#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Optional Luckfox 5.10 evaluation build.
set -euo pipefail
cd "$(dirname "$0")/.."
br=$PWD/build/br
mkdir -p out
scripts/build-userspace.sh
if [[ -x "$br/host/bin/m4" ]]; then export M4="$br/host/bin/m4"; fi
scripts/kernel.sh
# Stage the module built against this kernel, then relink the embedded archive.
mkdir -p build/modules/usr/bin
"$br/host/bin/arm-linux-gcc" -std=gnu11 "-DEG_VERSION=\"$(scripts/firmware-version.sh)\"" -Wall -Wextra -Werror -Os -s \
    src/lcd.c src/pattern.c src/graphics.c src/screen.c src/link.c src/decode.c src/listen.c src/diagnostics.c -lpcap -lgpiod -o build/modules/usr/bin/eg-lcd
make -C "$br" -j8 BR2_ROOTFS_OVERLAY="$PWD/firmware/overlay $PWD/build/modules $PWD/build/internet/overlay"
KERNEL_SRC="$PWD/build/sdk/kernel/linux-5.10-origin"
export KERNEL_SRC ARCH=arm BSP_TOP=bsp/ CROSS_COMPILE="$br/host/opt/ext-toolchain/bin/arm-linux-"
make -C "$KERNEL_SRC" O="$PWD/build/kernel" -j8 "CFLAGS_platsmp.o=-include $PWD/bootloader/lume_smp.h" zImage
scripts/dtb.sh
scripts/package.sh
python3 -B bootloader/bundle.py
