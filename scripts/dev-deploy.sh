#!/usr/bin/env bash
# Replace only the running RAM copy, keeping one rollback copy.
set -euo pipefail
cd "$(dirname "$0")/.."
bin=build/dev/eg-lcd
build/br/host/bin/arm-linux-gcc -std=gnu11 "-DEG_VERSION=\"$(scripts/firmware-version.sh)\"" -Wall -Wextra -Werror -Os -s \
    src/lcd.c src/pattern.c src/graphics.c src/screen.c src/link.c src/decode.c src/listen.c src/diagnostics.c \
    -lpcap -lgpiod -o "$bin"
hash=$(sha256sum "$bin" | cut -d' ' -f1)
scripts/dev-ssh --upload "$bin"
scripts/dev-ssh "sh -s -- $hash" <<'REMOTE'
set -eu
grep -Eq '^(rootfs|none) / rootfs ' /proc/mounts
cd /run/egdev
app=/usr/bin/eg-lcd
service=/etc/init.d/S99ethergull
cp next "$app.next"
chmod 755 "$app.next"
sha256sum "$app.next" | grep -q "^$1 "
cp "$app" previous
"$service" stop
sleep 1
mv "$app.next" "$app"
"$service" start
sleep 2
if [ "$(readlink /proc/$(cat /run/ethergull.pid)/exe)" != "$app" ]; then
    cat /run/ethergull.log >&2
    cp previous "$app.rollback"
    mv "$app.rollback" "$app"
    "$service" start
    exit 1
fi
sha256sum "$app"
cat /run/ethergull.pid /proc/sys/kernel/random/boot_id
head -5 /run/ethergull.log
REMOTE
