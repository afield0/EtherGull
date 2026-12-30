#!/usr/bin/env bash
# Independent RAM development build. No SDK wrapper or flashing commands.
set -euo pipefail
cd "$(dirname "$0")/.."
br=$PWD/build/br
src=$PWD/build/buildroot-2026.11
mkdir -p build out
if [[ ! -d "$src" ]]; then
    curl -fLSs https://buildroot.org/downloads/buildroot-2026.11.tar.xz -o build/br.tar.xz
    echo '55ca95e9c864403ebd87e346110a68d8c079644e9922cd886872674e4797d616  build/br.tar.xz' | sha256sum -c -
    tar xf build/br.tar.xz -C build
fi
make -C "$src" O="$br" BR2_DEFCONFIG="$PWD/firmware/lume_defconfig" defconfig
"$src/utils/config" --file "$br/.config" --set-str BR2_PACKAGE_BUSYBOX_CONFIG_FRAGMENT_FILES "$PWD/firmware/busybox.fragment"
make -C "$br" olddefconfig
make -C "$br" -j8 BR2_ROOTFS_OVERLAY="$PWD/firmware/overlay"
if [[ -x "$br/host/bin/m4" ]]; then export M4="$br/host/bin/m4"; fi
scripts/build-internet.sh
scripts/kernel.sh
# Stage the module built against this kernel, then relink the embedded archive.
mkdir -p build/modules/usr/bin
"$br/host/bin/arm-linux-gcc" -std=gnu11 "-DEG_VERSION=\"$(scripts/firmware-version.sh)\"" -Wall -Wextra -Werror -Os -s \
    src/lcd.c src/pattern.c src/graphics.c src/screen.c src/link.c src/decode.c src/listen.c src/diagnostics.c -lpcap -lgpiod -o build/modules/usr/bin/eg-lcd
make -C "$br" -j8 BR2_ROOTFS_OVERLAY="$PWD/firmware/overlay $PWD/build/modules"
KERNEL_SRC="$PWD/build/sdk/kernel/linux-5.10-origin"
export KERNEL_SRC ARCH=arm BSP_TOP=bsp/ CROSS_COMPILE="$br/host/opt/ext-toolchain/bin/arm-linux-"
make -C "$KERNEL_SRC" O="$PWD/build/kernel" -j8 "CFLAGS_platsmp.o=-include $PWD/bootloader/lume_smp.h" zImage
scripts/dtb.sh
scripts/package.sh
python3 -B bootloader/bundle.py
