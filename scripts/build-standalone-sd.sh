#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Build a regular file only. No root or attached device required.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PATH:/usr/sbin"
loader=direct
output=build/ethergull-sd.img
case "${1:-}" in
    --splash) loader=splash-trial; output=build/ethergull-splash-sd.img ;;
    --lab) loader=lab-card; output=build/ethergull-lab-sd.img ;;
    --fel) loader=fel-card; output=build/ethergull-fel-sd.img ;;
    --fast) loader=fast-card; output=build/ethergull-fast-sd.img ;;
    "") ;;
    *) echo "Usage: $0 [--fast|--fel|--lab|--splash]" >&2; exit 2 ;;
esac
if (( $# > 1 )); then
    if [[ $# != 3 || $2 != --ssh-pub || ( $loader != lab-card && $loader != splash-trial ) ]]; then
        echo 'Expected --lab or --splash followed by --ssh-pub FILE' >&2
        exit 2
    fi
    key=$(experimental/lume/eg-ssh key "$3") || { echo "Invalid Ed25519 public key" >&2; exit 1; }
fi
make -C bootloader "$loader"
if [[ $loader == fel-card ]]; then
    make -C bootloader fast-card sd-trial
fi
if [[ $loader == lab-card || $loader == splash-trial ]]; then
    boot=build/upstream/loader/ddr-card.bin
    payload=EGLAB.BIN
    if [[ $loader == splash-trial ]]; then
        boot=build/splash/ddr-card.bin
        payload=EGSPLASH.BIN
    fi
    python3 -B bootloader/lab_media.py
else
    boot=build/bootloader/$loader.bin
    scripts/stage-sd.sh --direct
fi
tmp=$(mktemp -d build/sd-image.XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
img="$tmp/ethergull-sd.img"
truncate -s 256M "$img"
printf 'label: dos\nunit: sectors\n\nstart=32768, type=c\n' | sfdisk "$img"
dd if="$boot" of="$img" bs=512 seek=16 conv=notrunc status=none
dd if="$img" bs=512 skip=16 count=128 status=none | cmp - "$boot"
truncate -s 240M "$tmp/fat"
mkfs.vfat -F 32 -h 32768 -n ETHERGULL "$tmp/fat"
files=(zImage linux.dtb felsd.dtb ethergull.ini)
stage=build/sd
if [[ $loader == lab-card || $loader == splash-trial ]]; then
    stage=$tmp
    cp build/upstream/images/fast/EGLAB.BIN "$stage/$payload"
    printf 'mode=active\nchecks=yes\ninternet=yes\nipv6=yes\n' > "$stage/ethergull.ini"
    cp experimental/lume/SSH.TXT "$stage/"
    files=("$payload" ethergull.ini SSH.TXT)
    if [[ -n ${key:-} && $# == 3 ]]; then
        printf '%s\n' "$key" > "$stage/ssh.pub"
        files+=(ssh.pub)
    fi
elif [[ $loader != direct ]]; then
    stage=$tmp
    cp build/fast-sd.bin "$stage/EGDEV.BIN"
    cp build/sd/ethergull.ini "$stage/"
    files=(EGDEV.BIN ethergull.ini)
fi
(cd "$stage" && sha256sum "${files[@]}") > "$tmp/SHA256SUMS"
for f in "${files[@]}"; do mcopy -i "$tmp/fat" "$stage/$f" ::/; done
mcopy -i "$tmp/fat" "$tmp/SHA256SUMS" ::/
fsck.vfat -n "$tmp/fat"
dd if="$tmp/fat" of="$img" bs=1M seek=16 conv=notrunc,sparse status=none
for f in "${files[@]}"; do
    mtype -i "$img@@16777216" "::$f" | cmp - "$stage/$f"
done
mv -T "$img" "$output"
sha256sum "$output" >"$output.sha256"
echo "Experimental standalone card image built in $output"
