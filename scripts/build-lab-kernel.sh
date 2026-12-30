#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -f build/env ]]; then source build/env; fi
lab=$PWD/build/upstream
src=$lab/linux-6.18.71
obj=$lab/obj
spec=$PWD/experimental/lume
mkdir -p "$obj" "$lab/images"
if [[ ! -d $src ]]; then
    (
        cd "$lab"
        curl -fSL --retry 2 https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.18.71.tar.xz -o linux-6.18.71.tar.xz
        echo 'd11c81147c62c5e79497a5b21c53e157cc76ffca768b677f52d8433664896536  linux-6.18.71.tar.xz' | sha256sum -c -
        tar xf linux-6.18.71.tar.xz
    )
fi
export ARCH=arm CROSS_COMPILE="$PWD/build/br/host/opt/ext-toolchain/bin/arm-linux-"
target=$PWD/build/br/target
cat >"$lab/initramfs.list" <<LIST
dir /bin 755 0 0
dir /dev 755 0 0
nod /dev/console 600 0 0 c 5 1
dir /lib 755 0 0
dir /proc 755 0 0
dir /sys 755 0 0
dir /tmp 1777 0 0
file /bin/busybox $target/bin/busybox 755 0 0
slink /bin/sh busybox 777 0 0
file /lib/libc.so $target/lib/libc.so 755 0 0
slink /lib/ld-musl-armhf.so.1 libc.so 777 0 0
file /init $spec/init 755 0 0
LIST
cp "$spec/defconfig" "$obj/.config"
"$src/scripts/config" --file "$obj/.config" --set-str INITRAMFS_SOURCE "$lab/initramfs.list"
make -s -C "$src" O="$obj" olddefconfig
make -s -C "$src" O="$obj" -j8 "CFLAGS_platsmp.o=-include $PWD/bootloader/lume_smp.h" zImage
dtc -I dts -O dtb -o "$lab/images/lume.dtb" "$spec/lume.dts"
cp "$obj/arch/arm/boot/zImage" "$lab/images/"
(cd "$lab/images" && sha256sum zImage lume.dtb >SHA256SUMS)
