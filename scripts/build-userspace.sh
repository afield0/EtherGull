#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Shared ARM toolchain and userspace. No kernel, board files or flash tools.
set -euo pipefail
cd "$(dirname "$0")/.."
br=$PWD/build/br
src=$PWD/build/buildroot-2026.11
mkdir -p build
if [[ ! -d "$src" ]]; then
    if [[ ! -f build/br.tar.xz ]]; then
        curl -fLSs --retry 2 https://buildroot.org/downloads/buildroot-2026.11.tar.xz -o build/br.tar.xz.part
        mv build/br.tar.xz.part build/br.tar.xz
    fi
    echo '55ca95e9c864403ebd87e346110a68d8c079644e9922cd886872674e4797d616  build/br.tar.xz' | sha256sum -c -
    tar xf build/br.tar.xz -C build
fi
make -C "$src" O="$br" BR2_DEFCONFIG="$PWD/firmware/lume_defconfig" defconfig
"$src/utils/config" --file "$br/.config" --set-str BR2_PACKAGE_BUSYBOX_CONFIG_FRAGMENT_FILES "$PWD/firmware/busybox.fragment"
make -C "$br" olddefconfig
make -C "$br" -j8 BR2_ROOTFS_OVERLAY="$PWD/firmware/overlay"
if [[ -x "$br/host/bin/m4" ]]; then export M4="$br/host/bin/m4"; fi
scripts/build-internet.sh
