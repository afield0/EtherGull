#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Run from the lab serial shell. Files stay in the RAM filesystem.
set -eu
rounds=${1:-90}
test "$rounds" -gt 0
test "$(cat /sys/devices/system/cpu/online)" = 0-3
expected=83ee47245398adee79bd9c0a8bc57b821e92aba10f5f9ade8a5d1fae4d8c4302
dir=$(mktemp -d /tmp/soak.XXXXXX)
echo "Saving worker results in $dir"
spi_count() {
    awk '/ 49 Level.*sun6i-spi/ { print $2+$3+$4+$5 }' /proc/interrupts
}
before=$(spi_count)
cat /proc/uptime
head -5 /proc/stat
pids=""
for n in 1 2 3 4; do
    (
        for i in $(seq 1 "$rounds"); do
            dd if=/dev/zero bs=65536 count=512 2>/dev/null | sha256sum
        done
    ) >"$dir/hash$n" &
    pids="$pids $!"
done
for pid in $pids; do wait "$pid"; done
cat /proc/uptime
head -5 /proc/stat
for n in 1 2 3 4; do
    test "$(grep -cx "$expected  -" "$dir/hash$n")" -eq "$rounds"
done
test "$(cat /sys/devices/system/cpu/online)" = 0-3
pidof eg-lcd >/dev/null
test "$(spi_count)" -gt "$before"
if dmesg | grep -Ei 'timeout transferring|WARNING:|BUG:|detected stall|Oops:|SPI transfer failed'; then
    exit 1
fi
echo "Verified $((4 * rounds)) digests and SPI activity"
