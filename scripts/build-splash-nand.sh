#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Build an isolated 5.10 handoff payload using a verified production archive.
set -euo pipefail
cd "$(dirname "$0")/.."
source build/env
pins=$(realpath "${1:?pass the production archive directory}")
(cd "$pins" && sha256sum -c SHA256SUMS)
dst=$PWD/build/splash-nand
obj=$dst/kernel
export KERNEL_SRC=$PWD/build/sdk/kernel/linux-5.10-origin ARCH=arm BSP_TOP=bsp/
export CROSS_COMPILE=$PWD/build/br/host/opt/ext-toolchain/bin/arm-linux-
mkdir -p "$dst/overlay/usr/bin"
build/br/host/bin/arm-linux-gcc -std=gnu11 -DEG_BOOT_SPLASH "-DEG_VERSION=\"$(scripts/firmware-version.sh)\"" \
    -Wall -Wextra -Werror -Os -s src/lcd.c src/pattern.c src/graphics.c src/screen.c src/link.c src/decode.c \
    src/listen.c src/diagnostics.c -lpcap -lgpiod -o "$dst/overlay/usr/bin/eg-lcd"
# Append a second newc archive to replace only the display executable.
( gzip -dc "$pins/rootfs.cpio.gz"; cd "$dst/overlay"
  echo usr/bin/eg-lcd | cpio --quiet -o -H newc --owner=0:0
) | gzip -n -9 >"$dst/rootfs.cpio.gz"
if [[ ! -d $obj ]]; then cp -a build/kernel "$obj"; fi
"$KERNEL_SRC/scripts/config" --file "$obj/.config" --set-str INITRAMFS_SOURCE "$dst/rootfs.cpio.gz"
make -s -C "$KERNEL_SRC" O="$obj" olddefconfig
make -s -C "$KERNEL_SRC" O="$obj" -j8 "CFLAGS_platsmp.o=-include $PWD/bootloader/lume_smp.h" zImage
cmp "$dst/rootfs.cpio.gz" "$obj/usr/initramfs_inc_data"
cp "$obj/arch/arm/boot/zImage" "$dst/"
cp "$pins/nand.dtb" "$dst/"
args=$(fdtget "$dst/nand.dtb" /chosen bootargs)
[[ $args == *" maxcpus=4 "*" ethergull_source=nand" ]]
fdtput -t s "$dst/nand.dtb" /chosen bootargs "${args% ethergull_source=nand} ethergull_splash=0 ethergull_source=nand"
PYTHONPATH=bootloader python3 -B - <<'PY'
from pathlib import Path
from lab_media import bundle
out = Path('build/splash-nand')
(out/'boot.eg01').write_bytes(bundle(2,(out/'nand.dtb').read_bytes(),(out/'zImage').read_bytes()))
PY
make -s -C bootloader splash-nand PINS="$pins"
cmp "$pins/ddr-media.bin" "$dst/ddr-media.bin"
(cd "$dst" && sha256sum boot.eg01 zImage nand.dtb rootfs.cpio.gz ddr-selector.bin ddr-media.bin > SHA256SUMS)
