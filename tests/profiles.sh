#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
# Execute the same AWK implementation as the board.
cat >"$tmp/awk" <<'SH'
#!/bin/sh
exec qemu-arm -L build/br/staging build/br/target/bin/busybox awk "$@"
SH
chmod +x "$tmp/awk"
export PATH="$tmp:$PATH"
profile=firmware/overlay/usr/bin/eg-profile
test "$("$profile" firmware/ethergull.ini)" = 'silent yes yes - - - CARD yes yes yes'
printf ' Mode = Active\r\nVLAN=78\r\nGateway=192.0.2.1\r\nspeed=1000\n' >"$tmp/input"
test "$("$profile" "$tmp/input")" = 'active yes yes 1000 78 192.0.2.1 CARD yes yes yes'
printf 'mode=development\nipv6=no\nchecks=no\ninternet=no\n' >"$tmp/input"
test "$("$profile" "$tmp/input")" = 'development no no - - - CARD no yes yes'
test "$("$profile" tests/bench/ethergull.ini)" = 'active yes yes 1000 42 192.0.2.1 CARD yes no yes'
printf 'mode=silent\neth0=no\neth1=no\n' >"$tmp/input"
test "$("$profile" "$tmp/input")" = 'silent yes yes - - - CARD yes no no'
for option in mode=silent eth0=true eth1=off eth2=no vlan=4095 vlan=0 gateway=192.168.1.256 unknown=yes internet=maybe 'speed=10;exit'; do
    printf 'mode=active\n%s\n' "$option" >"$tmp/input"
    if "$profile" "$tmp/input" >"$tmp/result"; then exit 1; fi
    grep -qx 'silent no no - - - INVALID no no no' "$tmp/result"
done
echo 'ARM profile validation passed'
