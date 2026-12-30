#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/build/br/host/bin:$PATH"
patches=$PWD/build/buildroot-2026.11/package/sudo
mkdir -p build/dev
cd build/dev
name=sudo-1.9.17p2
file=$name.tar.gz
if [[ ! -f $file ]]; then
    curl -fsSL "https://www.sudo.ws/sudo/dist/$file" -o "$file.part"
    mv "$file.part" "$file"
fi
echo "4a38a1ab3adb1199257edc2a7c4a2bd714665eb605b04368843b06dada2cfcfb  $file" | sha256sum -c -
tmp=$(mktemp -d "$PWD/sudo-build.XXXXXX")
tar xf "$file" -C "$tmp"
out=$PWD/sudo
cd "$tmp/$name"
for p in "$patches"/*.patch; do patch -p1 <"$p"; done
CFLAGS=-Os ./configure --host=arm-linux --prefix=/usr --sysconfdir=/etc \
    --without-pam --without-sendmail --without-lecture --without-ldap \
    --disable-zlib --disable-openssl --disable-nls --disable-log-server \
    --enable-static-sudoers --disable-shared-libutil --without-interfaces
make -j8
arm-linux-strip -o "$out" src/sudo
arm-linux-readelf -d "$out" | grep NEEDED
