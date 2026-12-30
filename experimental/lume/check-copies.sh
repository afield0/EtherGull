#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Use two different EG01 NAND images stored in RAM.
set -eu
[ "$#" -eq 2 ] && [ "$1" != "$2" ] || exit 2
worker() {
    i=0
    while [ "$i" -lt 25 ]; do
        /sbin/eg-boot-volume validate "$1" || return 1
        i=$((i + 1))
    done
}
worker "$1" &
a=$!
worker "$2" &
b=$!
status=0
wait "$a" || status=1
wait "$b" || status=1
[ "$status" = 0 ] || exit 1
echo "Both images passed 25 RAM copy and CRC checks each"
