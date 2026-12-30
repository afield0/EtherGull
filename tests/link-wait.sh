#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
sed -n '/^up() {/,/^while :; do$/{ /^while :; do$/!p; }' firmware/overlay/usr/bin/eg-network |
    sed 's|/sys/class/net/|./|' > "$tmp/functions"
(
cd "$tmp"
mkdir eth0 eth1
. ./functions
sleep() {
    sleeps=$((sleeps+1))
    if [ "$sleeps" -le 50 ]; then test "$1" = 0.1; else test "$1" = 1; fi
    if [ "$sleeps" -eq 51 ]; then echo 1 > eth1/carrier; fi
    test "$sleeps" -le 51
}
mode=active eth0=yes eth1=yes
sleeps=0
echo 1 > eth0/carrier
echo 1 > eth1/carrier
wait_for_link
test "$dev" = eth1
eth1=no
wait_for_link
test "$dev" = eth0
eth0=no eth1=yes
wait_for_link
test "$dev" = eth1
eth0=yes
echo 0 > eth1/carrier
wait_for_link
test "$dev" = eth0
test "$sleeps" = 0
mode=development
wait_for_link
test "$dev" = eth1
test "$sleeps" = 51
)
echo 'Link priority, development port restriction and polling backoff passed'
