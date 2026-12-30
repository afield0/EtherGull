#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Exercise the actual profile decision with a synthetic card and sysfs.
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mkdir -p "$tmp"/{run,mnt/profile,sys/class/mmc_host/mmc0,dev}
export PATH="$PWD/firmware/overlay/usr/bin:$PATH"
sed -e '/^# The MMC host/,$d' -e "s@/etc/ethergull.ini@$tmp/ethergull.ini@g;s@/sys/@$tmp/sys/@g;s@/dev/@$tmp/dev/@g;s@/mnt/@$tmp/mnt/@g;s@/run/@$tmp/run/@g;s@/bin/eg-ssh@$PWD/experimental/lume/eg-ssh@g;s/-b /-f /g" \
    firmware/overlay/usr/bin/eg-network >"$tmp/choose"
mount() { return 0; }
umount() { return 0; }
source "$tmp/choose"
test "$(choose_profile)" = 'active yes yes - - - DEFAULT yes yes yes'
cp tests/bench/ethergull.ini "$tmp/ethergull.ini"
test "$(choose_profile)" = 'active yes yes 1000 42 192.0.2.1 RAM yes no yes'
touch "$tmp/dev/mmcblk0"
invalid='silent no no - - - INVALID no no no'
test "$(choose_profile)" = "$invalid"
printf 'mode=active\neth0=typo\n' >"$tmp/mnt/profile/ethergull.ini"
test "$(choose_profile)" = "$invalid"
head -c 4097 /dev/zero >"$tmp/mnt/profile/ethergull.ini"
test "$(choose_profile)" = "$invalid"
test ! -e "$tmp/run/gull.pub"
printf 'mode=silent\n' >"$tmp/mnt/profile/ethergull.ini"
ssh-keygen -q -t ed25519 -N '' -f "$tmp/id"
cp "$tmp/id.pub" "$tmp/mnt/profile/ssh.pub"
test "$(choose_profile)" = 'silent yes yes - - - CARD yes yes yes'
test ! -e "$tmp/run/gull.pub"
printf 'mode=active\n' >"$tmp/mnt/profile/ethergull.ini"
test "$(choose_profile)" = 'active yes yes - - - CARD yes yes yes'
cmp "$tmp/run/gull.pub" <(cut -d' ' -f1-2 "$tmp/id.pub")
echo 'Card-free Active, Silent and keyed Active profile selection passed'
