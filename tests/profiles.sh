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
printf 'mode=development\nscreen_link=0\nSCREEN_HEALTH=60\nscreen_ipv4=1\n' >"$tmp/input"
test "$("$profile" "$tmp/input")" = 'development yes yes - - - CARD yes yes yes link:0 health:60 ipv4:1'
sed 's/^#screen_/screen_/' firmware/ethergull.ini >"$tmp/input"
test "$("$profile" "$tmp/input")" = 'silent yes yes - - - CARD yes yes yes link:5 health:5 ipv4:5 lldp:5 cdp:5 internet:5 checks:5 profile:5 vlan:5 ipv6:5 ot:5 system:5'
for option in screen_health=61 screen_link=-1 screen_fake=4 screen_ot=1.5 screen_ipv4= screen_cdp=01 $'screen_health=2\nSCREEN_HEALTH=0' mode=silent eth0=true eth1=off eth2=no vlan=4095 vlan=0 gateway=192.168.1.256 unknown=yes internet=maybe 'speed=10;exit'; do
    printf 'mode=active\n%s\n' "$option" >"$tmp/input"
    if "$profile" "$tmp/input" >"$tmp/result"; then exit 1; fi
    grep -qx 'silent no no - - - INVALID no no no' "$tmp/result"
done
echo 'ARM profile validation passed'
