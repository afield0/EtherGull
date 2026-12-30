#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cc=(build/br/host/bin/arm-linux-gcc -std=gnu11 "-DEG_VERSION=\"$(scripts/firmware-version.sh)\"" -Wall -Wextra -Werror -Os)
"${cc[@]}" -Dmain=lcd_main -c src/lcd.c -o "$tmp/lcd.o"
"${cc[@]}" tests/lcd-bus.c "$tmp/lcd.o" src/pattern.c src/graphics.c src/screen.c src/link.c src/decode.c src/listen.c src/diagnostics.c -lpcap \
    -Wl,--wrap=open,--wrap=ioctl,--wrap=nanosleep -o "$tmp/mock"
for mode in check loopback bars; do
    timeout 5 qemu-arm -cpu cortex-a7 -L build/br/staging "$tmp/mock" "$mode"
done
"${cc[@]}" tests/link-screen.c src/link.c src/graphics.c src/screen.c src/decode.c -o "$tmp/link-screen"
qemu-arm -cpu cortex-a7 -L build/br/staging "$tmp/link-screen" build/link-preview.rgb
"${cc[@]}" tests/discovery.c src/decode.c -o "$tmp/discovery"
qemu-arm -cpu cortex-a7 -L build/br/staging "$tmp/discovery"
"${cc[@]}" tests/diagnostics.c src/diagnostics.c src/screen.c src/graphics.c src/decode.c -o "$tmp/diagnostics"
qemu-arm -cpu cortex-a7 -L build/br/staging "$tmp/diagnostics"
"${cc[@]}" tests/phy.c -Wl,--wrap=ioctl -o "$tmp/phy"
qemu-arm -cpu cortex-a7 -L build/br/staging "$tmp/phy"
