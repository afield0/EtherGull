#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Assemble a FAT partition's files locally. No block device access.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ $# -gt 1 || ( $# -eq 1 && $1 != --direct ) ]]; then
    echo "Usage: $0 [--direct]" >&2
    exit 2
fi
dir=build/sd
mkdir -p "$dir"
(cd out && sha256sum -c SHA256SUMS)
python3 -B bootloader/linux_handoff.py
python3 -B bootloader/linux_handoff.py --source fel-sd
cp build/bootloader/felsd.dtb "$dir/"
cp out/{zImage,lume.dtb} build/bootloader/linux.dtb "$dir/"
sed 's/^mode=silent$/mode=active/' firmware/ethergull.ini > "$dir/ethergull.ini"
# Standalone images need neither U-Boot scripts nor the SDK mkimage utility.
if [[ ${1:-} == --direct ]]; then exit 0; fi
mkimage=$(command -v mkimage || echo "$PWD/build/sdk/prebuilt/hostbuilt/linux-x86/bin/mkimage")
cd "$dir"
# Bound each load and reject short reads before attempting a boot.
dt=$(stat -c %s lume.dtb)
kernel=$(stat -c %s zImage)
((dt > 0 && dt < 0x40000 && kernel > 0 && kernel < 0xb00000))
cat > boot.cmd <<END
echo EtherGull microSD test
if fatload mmc 0:1 43000000 lume.dtb $(printf %x "$((dt+1))") && itest.l 0x\${filesize} == $(printf 0x%x "$dt") && fatload mmc 0:1 43100000 zImage $(printf %x "$((kernel+1))") && itest.l 0x\${filesize} == $(printf 0x%x "$kernel") && fdt addr 43000000 40000; then
    setenv bootargs console=ttyAS0,115200 clk_ignore_unused rdinit=/init mem=128M cma=8M loglevel=4 ethergull_source=uboot-sd
    bootz 43100000 - 43000000
fi
echo EtherGull SD boot failed
END
"$mkimage" -A arm -O linux -T script -C none -n 'EtherGull SD' -d boot.cmd boot.scr
sha256sum zImage lume.dtb linux.dtb felsd.dtb boot.cmd boot.scr > SHA256SUMS
