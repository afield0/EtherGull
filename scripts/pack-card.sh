#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Called inside an exported, tested release tree.
set -euo pipefail
cd "$(dirname "$0")/.."
version=$(scripts/firmware-version.sh)
read -r release revision < RELEASE
name=ethergull-lume-$release-${revision:0:8}
[[ ${PWD##*/} == "$name" ]]
(cd build && sha256sum -c SHA256SUMS-6.18)
card=build/ethergull-splash-sd.img
fat="$card@@16777216"
diff -u <(printf '%s\n' EGSPLASH.BIN SHA256SUMS SSH.TXT ethergull.ini | LC_ALL=C sort) \
    <(mdir -b -i "$fat" ::/ | sed 's@^::/@@' | LC_ALL=C sort)
mtype -i "$fat" ::EGSPLASH.BIN | cmp - build/upstream/images/fast/EGLAB.BIN
mtype -i "$fat" ::ethergull.ini | cmp - <(printf 'mode=active\nchecks=yes\ninternet=yes\nipv6=yes\n')
mtype -i "$fat" ::SSH.TXT | cmp - experimental/lume/SSH.TXT
dd if="$card" bs=512 skip=16 count=128 status=none | cmp - build/splash/ddr-card.bin
ram=build/upstream/obj/usr/initramfs_data.cpio
cpio -i --quiet --to-stdout bin/eg-lcd <"$ram" | cmp - build/upstream/eg-lcd
grep -aFq "6.18 $version" build/upstream/eg-lcd
cpio -it --quiet <"$ram" >build/initramfs-files
if grep -Ei 'authorized_keys|ssh[.]pub|host_key|/ssh-host|etc/ethergull.ini|[.]key$' build/initramfs-files ||
   grep -aEl -- '-----BEGIN ([A-Z0-9]+ )?PRIVATE KEY-----' "$ram" "$card" ||
   find . -path ./build -prune -o -type f -print0 | xargs -0 -s 1048576 grep -aEl -- '-----BEGIN ([A-Z0-9]+ )?PRIVATE KEY-----'; then
    echo 'Unexpected key or personal configuration' >&2
    exit 1
fi
mkdir ../artifacts
out=$(realpath ../artifacts)
xz -T2 -3 -c "$card" >"$out/$name.img.xz"
xz -dc "$out/$name.img.xz" | cmp - "$card"
tar -C .. --exclude="$name/build" -czf "$out/$name-source.tar.gz" "$name"
cp RELEASE LICENSE docs/card-release.md "$out/"
dl=${BR2_DL_DIR:-$PWD/build/buildroot-2026.11/dl}
if [[ ! -f build/musl-1.2.6.tar.gz ]]; then
    curl -fsSL --retry 2 https://musl.libc.org/releases/musl-1.2.6.tar.gz -o build/musl-1.2.6.tar.gz
fi
echo 'd585fd3b613c66151fc3249e8ed44f77020cb5e6c1e635a616d3f9f82460512a  build/musl-1.2.6.tar.gz' | sha256sum -c -
mkdir -p build/third-party/{notices,dl}
tp=$PWD/build/third-party
cp build/{br.tar.xz,musl-1.2.6.tar.gz} "$tp/"
cp --parents -t "$tp" build/upstream/linux-6.18.71.tar.xz build/dev/{dropbear-2026.94.tar.bz2,sudo-1.9.17p2.tar.gz} \
    build/internet/{curl-8.23.0.tar.xz,mbedtls-3.6.7.tar.bz2}
for pkg in busybox/busybox-1.38.0.tar.bz2 iproute2/iproute2-7.3.0.tar.xz ethtool/ethtool-7.2.tar.xz \
    libgpiod/libgpiod-1.6.5.tar.xz libpcap/libpcap-1.11.0.tar.gz; do
    (cd "$dl" && cp --parents "$pkg" "$tp/dl")
done
cp build/internet/overlay/usr/share/ethergull/ca.pem "$tp/"
cp /usr/share/doc/ca-certificates/copyright "$tp/notices/ca-certificates"
cp build/br/host/opt/ext-toolchain/{summary.csv,README.txt} "$tp/notices"
tar xfO build/musl-1.2.6.tar.gz musl-1.2.6/COPYRIGHT >"$tp/notices/musl"
tar xfO build/dev/sudo-1.9.17p2.tar.gz sudo-1.9.17p2/LICENSE.md >"$tp/notices/sudo"
for file in build/br/build/{busybox-1.38.0/LICENSE,iproute2-7.3.0/COPYING,ethtool-7.2/{COPYING,LICENSE},libgpiod-1.6.5/COPYING,libpcap-1.11.0/LICENSE} \
    build/dev/dropbear-2026.94/LICENSE build/internet/{curl-8.23.0/COPYING,mbedtls-3.6.7/LICENSE}; do
    cp "$file" "$tp/notices/$(basename "$(dirname "$file")")-${file##*/}"
done
tar -C build -cf "$out/$name-third-party.tar" third-party
cd "$out"
sha256sum "$name"* RELEASE LICENSE card-release.md >SHA256SUMS
sha256sum -c SHA256SUMS
echo "Candidate in $out"
