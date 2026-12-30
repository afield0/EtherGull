#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Optional real Internet checks on one direct cable. Run as an ordinary user.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
dev=${1:-}
mac=${2:-}
seconds=${3:-120}
if [[ $EUID == 0 || $# -gt 3 || ! $dev =~ ^[a-zA-Z0-9_-]{1,15}$ ||
      ! $mac =~ ^([0-9a-f]{2}:){5}[0-9a-f]{2}$ ||
      ! $seconds =~ ^[1-9][0-9]{0,2}$ ]] || (( seconds > 180 )); then
    echo "Usage: $0 USB_ADAPTER ETH1_MAC [1-180 seconds]" >&2
    exit 2
fi
for tool in pasta ip lsns dnsmasq nft; do command -v "$tool" >/dev/null; done
sudo -n true
adapter=/sys/class/net/$dev
[[ $(realpath "$adapter/device") == */usb[0-9]*/* && ! -e $adapter/master &&
   ! -e $adapter/wireless && $(cat "$adapter/type") == 1 ]] || exit 1
before=$(cat "$adapter/address")
[[ $before != "$mac" && $dev != wan ]]
ip -j addr show dev "$dev" | python3 -I -c '
import json, sys
link, = json.load(sys.stdin)
if "UP" not in link["flags"] or any(a["scope"] != "link" for a in link["addr_info"]):
    sys.exit("Require an unused USB adapter with no assigned network")'
[[ -z $(ip -4 route show table all dev "$dev") && -z $(ip -6 route show default dev "$dev") ]]
ns=eg-online-$$
tmp=$(mktemp -d)
attach=0
moved=0
run() { sudo -n ip netns exec "$ns" "$@"; }
cleanup() {
    set +e
    if (( attach )); then
        for p in $(sudo -n ip netns pids "$ns"); do
            if [[ $(cat "/proc/$p/comm") = dnsmasq ]]; then run kill -TERM "$p"; fi
        done
    fi
    if (( moved )); then
        run ip link set "$dev" down
        run ip address flush dev "$dev"
        run ip link set "$dev" netns "$$"
    fi
    if (( attach )); then
        sudo -n ip netns del "$ns"
    fi
    if [[ -n ${pid:-} && "$(readlink /proc/"$pid"/ns/net)" == "$net" ]]; then kill "$pid"; fi
    if (( moved )); then
        if [[ $(cat "$adapter/address") != "$before" ]] || ! sudo -n ip link set "$dev" up; then
            echo "Check USB adapter $dev after cleanup" >&2
            exit 1
        fi
    fi
    rm -f "$tmp/id" "$tmp"/hosts "$tmp"/rules
    rmdir "$tmp"
}
trap cleanup EXIT
trap 'exit 130' INT TERM
python3 -I - "$tmp" "$dev" "$mac" <<'PY'
from pathlib import Path
from ipaddress import IPv4Address
import sys,socket
d=Path(sys.argv[1])
hosts=[]
rules=[]
for host,proto in [('www.msftconnecttest.com','tcp dport 80'),('www.microsoft.com','tcp dport 443'),('time.cloudflare.com','udp dport 123'),('time.google.com','udp dport 123')]:
    ip=IPv4Address(socket.gethostbyname(host))
    if not ip.is_global or ip.is_multicast:
        sys.exit('Expected a public IPv4 address for '+host)
    hosts.append('--host-record='+host+','+str(ip))
    rules.append(f'ip daddr {ip} {proto} counter accept')
(d/'hosts').write_text('\n'.join(hosts)+'\n')
(d/'rules').write_text('''table ip eg {
 chain forward {
   type filter hook forward priority 0; policy drop;
   iifname "wan" oifname "%s" ip daddr 192.0.2.42 ct state established,related counter accept
   iifname "%s" oifname "wan" ether saddr %s ip saddr 192.0.2.42 jump probes
 }
 chain probes {
   ip daddr { 1.1.1.1, 8.8.8.8 } icmp type echo-request counter accept
   %s
 }
 chain postrouting {
   type nat hook postrouting priority srcnat; policy accept;
   oifname "wan" ip saddr 192.0.2.42 masquerade
 }
}
'''%(sys.argv[2],sys.argv[2],sys.argv[3],'\n   '.join(rules)))
PY
pasta --config-net --no-copy-addrs --no-copy-routes --no-map-gw -I wan -a 198.18.0.2 -n 24 -g 198.18.0.1 -m 1500 -4 -t none -u none -T none -U none --no-dhcp  /bin/sh -c 'readlink /proc/self/ns/net > "$1/id"; exec sleep 240' sh "$tmp" &
for i in {1..30}; do test ! -s "$tmp/id" || break; sleep .1; done
read -r net < "$tmp/id"
pid=$(lsns -t net -n -o NS,PID,COMMAND |awk -v id="${net:5:-1}" '$1==id && $3=="sleep" && $4=="240"{ print $2 }')
[[ $pid =~ ^[0-9]+$ && "$net" != "$(readlink /proc/self/ns/net)" && "$(readlink /proc/"$pid"/ns/net)" == "$net" ]]
sudo -n ip netns attach "$ns" "$pid"
attach=1
test "$(run readlink /proc/self/ns/net)" = "$net"
run ip -br addr
run nft -f - <"$tmp/rules"
run sysctl -w net.ipv4.ip_forward=1
# Only this namespace forwards traffic. Refuse an adapter swap during setup.
[[ $(cat "$adapter/address") == "$before" ]]
sudo -n ip link set "$dev" netns "$ns"
moved=1
run ip link set "$dev" up
run ip addr add 192.0.2.1/24 dev "$dev"
mapfile -t hosts <"$tmp/hosts"
run dnsmasq --conf-file=/dev/null --keep-in-foreground --log-facility=- --log-dhcp --log-queries --pid-file= \
    --bind-interfaces --interface="$dev" --except-interface=lo --no-resolv --no-hosts --leasefile-ro \
    --dhcp-host="$mac,192.0.2.42" --dhcp-ignore=tag:!known --dhcp-range=192.0.2.0,static,255.255.255.0,10m \
    --dhcp-option=6,192.0.2.1 --dhcp-option=3,192.0.2.1 --host-record=gateway.test,192.0.2.1 --local=/#/ "${hosts[@]}" &
service=$!
echo "Live probes enabled for $mac on $dev for $seconds seconds"
for ((i=0;i<seconds;i++)); do
    sleep 1
    kill -0 "$service"
done
run nft list table ip eg
