#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Small HTTPS client with statically linked TLS, using Buildroot's source pins.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/build/br/host/bin:$PATH"
pins="$PWD/build/buildroot-2026.11/package"
target="$PWD/build/internet/overlay/usr"
mkdir -p build/internet "$target/bin" "$target/share/ethergull"
cd build/internet
fetch() {
    local file=${1##*/}
    if [[ ! -f $file ]]; then
        curl -fsSL "$1" -o "$file.part"
        mv "$file.part" "$file"
    fi
    awk -v name="$file" '$1=="sha256" && $3==name {print $2"  "$3}' "$pins/$2/$2.hash" | sha256sum -c -
}
fetch https://github.com/Mbed-TLS/mbedtls/releases/download/mbedtls-3.6.7/mbedtls-3.6.7.tar.bz2 mbedtls
fetch https://curl.se/download/curl-8.23.0.tar.xz libcurl
if [[ ! -x curl-8.23.0/src/curl || ../../scripts/build-internet.sh -nt curl-8.23.0/src/curl ]]; then
    tar xf mbedtls-3.6.7.tar.bz2
    tar xf curl-8.23.0.tar.xz
    export CFLAGS="-Os -ffunction-sections -fdata-sections"
    make -C mbedtls-3.6.7 -j8 CC=arm-linux-gcc AR=arm-linux-ar lib
    (
        cd curl-8.23.0
        export LDFLAGS="-Wl,--gc-sections -L$PWD/../mbedtls-3.6.7/library"
        export CPPFLAGS="-I$PWD/../mbedtls-3.6.7/include"
        export PKG_CONFIG=/bin/false
        ./configure --host=arm-linux --with-mbedtls --without-openssl --disable-shared --enable-static \
            --without-libpsl --without-zlib --without-brotli --without-zstd --without-libidn2 \
            --without-nghttp2 --without-libssh2 --disable-manual --disable-docs --disable-ldap \
            --disable-ldaps --disable-ftp --disable-file --disable-rtsp --disable-dict --disable-telnet \
            --disable-tftp --disable-pop3 --disable-imap --disable-smb --disable-smtp --disable-gopher \
            --disable-mqtt --disable-proxy --disable-cookies --disable-libcurl-option --disable-ntlm \
            --with-ca-bundle=/usr/share/ethergull/ca.pem --without-ca-path
        make -j8
    )
fi
arm-linux-strip -o "$target/bin/eg-curl" curl-8.23.0/src/curl
# Use the unmodified Debian Mozilla root certificates, excluding locally disabled roots.
awk '/^mozilla\// {print "/usr/share/ca-certificates/"$0}' /etc/ca-certificates.conf |
    LC_ALL=C sort | xargs cat > "$target/share/ethergull/ca.pem"
grep -q 'BEGIN CERTIFICATE' "$target/share/ethergull/ca.pem"
