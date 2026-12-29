#!/usr/bin/env bash
# Build just the RAM-only SSH tools with the existing Lume cross compiler.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/build/br/host/bin:$PATH"
mkdir -p build/dev
cd build/dev
archive=dropbear-2026.94.tar.bz2
if [[ ! -f $archive ]]; then
    curl -fsSL "https://matt.ucc.asn.au/dropbear/releases/$archive" -o "$archive.part"
    mv "$archive.part" "$archive"
fi
echo "e098034a843699200c8c977a991fff73159735bf795d5f72ef672c41a6b1ae81  $archive" | sha256sum -c -
tar xf "$archive"
cd "${archive%.tar.bz2}"
cat >localoptions.h <<'OPTS'
#define DROPBEAR_SVR_PASSWORD_AUTH 0
#define DROPBEAR_SVR_LOCALTCPFWD 0
#define DROPBEAR_SVR_REMOTETCPFWD 0
#define DROPBEAR_SVR_AGENTFWD 0
#define DROPBEAR_SFTPSERVER 0
OPTS
CFLAGS="-Os" ./configure --host=arm-linux --disable-zlib --disable-lastlog --disable-utmp --disable-utmpx
make -j8 MULTI=1 PROGRAMS="dropbear dropbearkey scp"
arm-linux-strip -o ../dropbearmulti dropbearmulti
gzip -nc ../dropbearmulti > ../dropbearmulti.gz
