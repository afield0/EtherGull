#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Build a regular file only. No root or attached device required.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PATH:/usr/sbin"
make -C bootloader direct
scripts/stage-sd.sh --direct
tmp=$(mktemp -d build/sd-image.XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
img="$tmp/ethergull-sd.img"
truncate -s 256M "$img"
printf 'label: dos\nunit: sectors\n\nstart=32768, type=c\n' | sfdisk "$img"
dd if=build/bootloader/direct.bin of="$img" bs=512 seek=16 conv=notrunc status=none
dd if="$img" bs=512 skip=16 count=128 status=none | cmp - build/bootloader/direct.bin
truncate -s 240M "$tmp/fat"
mkfs.vfat -F 32 -h 32768 -n ETHERGULL "$tmp/fat"
files=(zImage linux.dtb felsd.dtb ethergull.ini)
(cd build/sd && sha256sum zImage linux.dtb felsd.dtb) > "$tmp/SHA256SUMS"
mcopy -i "$tmp/fat" build/sd/{zImage,linux.dtb,felsd.dtb,ethergull.ini} "$tmp/SHA256SUMS" ::/
fsck.vfat -n "$tmp/fat"
dd if="$tmp/fat" of="$img" bs=1M seek=16 conv=notrunc,sparse status=none
for f in "${files[@]}"; do
    mtype -i "$img@@16777216" "::$f" | cmp - "build/sd/$f"
done
mv -T "$img" build/ethergull-sd.img
sha256sum build/ethergull-sd.img >build/ethergull-sd.img.sha256
echo 'Experimental standalone card image built in build/ethergull-sd.img'
