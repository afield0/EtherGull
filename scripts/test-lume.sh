#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Offline checks of the 6.18 files. No device, legacy builds or NAND dumps.
set -euo pipefail
cd "$(dirname "$0")/.."
(cd build && sha256sum -c SHA256SUMS-6.18)
python3 -B bootloader/test_lab_boot.py
make -s -C bootloader nand test-audit boot0-update
python3 -B bootloader/test_boot0_update.py --upstream-nand
python3 -B bootloader/test_usb_update.py
make -s -C bootloader test-splash-sd test-upstream-nand test-cpu-clock test-ddr-cal
python3 -B tests/boot-volume.py
for t in profiles boot-profile card-ssh port-macs internet; do
    "tests/$t.sh"
done
sh tests/link-wait.sh
bash tests/release-check.sh
scripts/test-lcd.sh

# Run the actual ARM binaries embedded in the Linux image.
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
usr=build/upstream/obj/usr
cmp "$usr/initramfs_data.cpio" "$usr/initramfs_inc_data"
(cd "$tmp" && cpio -idm --no-absolute-filenames init 'bin/*' 'lib/*' 'sbin/*' 'usr/share/*') <"$usr/initramfs_data.cpio"
cmp "$tmp/init" experimental/lume/init
cmp "$tmp/lib/spinand.ko" build/upstream/spinand.ko
test -s "$tmp/usr/share/ethergull/ca.pem"
run_arm() { qemu-arm -cpu cortex-a7 -L "$tmp" "$tmp/$1" "${@:2}"; }
run_arm bin/busybox uname -m
run_arm sbin/ip -V
run_arm sbin/ethtool --version
run_arm bin/eg-curl --version >"$tmp/version"
grep ' https' "$tmp/version"
run_arm bin/eg-lcd raw >"$tmp/frame"
test "$(wc -c <"$tmp/frame")" = 153600
echo 'Linux 6.18 initramfs and ARM smoke tests passed'
