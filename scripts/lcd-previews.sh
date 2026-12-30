#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Regenerate the README previews with a native C compiler and FFmpeg.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cc -std=gnu11 -O2 -Wall -Wextra -Werror "-DEG_VERSION=\"$(scripts/firmware-version.sh)\"" \
    scripts/lcd-previews.c src/graphics.c src/screen.c src/decode.c -o "$tmp/render"
(cd "$tmp" && ./render)
for name in link lldp cdp address internet profile health; do
    ffmpeg -nostdin -loglevel error -f rawvideo -pixel_format rgb565be -video_size 240x320 \
        -i "$tmp/$name.rgb" -frames:v 1 -pix_fmt rgb24 -threads 1 -update 1 "$tmp/$name-preview.png"
done
cp "$tmp/"*-preview.png docs/
