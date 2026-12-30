#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Dedicated direct cable only. Never run a DHCP server in the host namespace.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
cd "$(dirname "$0")"
dev=${1:-}
mac=${2:-}
mode=${3:-normal}
seconds=${4:-120}
controlled=no
if [[ $seconds == auto ]]; then seconds=75; controlled=yes; fi
if [[ $EUID != 0 || ! $dev =~ ^[a-zA-Z0-9_-]{1,15}$ ||
      ! $mac =~ ^([0-9a-f]{2}:){5}[0-9a-f]{2}$ ||
      ! $seconds =~ ^[1-9][0-9]{0,3}$ || $# -gt 4 ]]; then
    echo "Usage: sudo $0 USB_INTERFACE ETH1_MAC [normal|portal|no-dhcp|no-dns|no-gateway|offline] [seconds]" >&2
    exit 2
fi
case "$mode" in normal|portal|no-dhcp|no-dns|no-gateway|offline) ;; *) exit 2;; esac
command -v dnsmasq >/dev/null
net=/sys/class/net/$dev
[[ $(realpath "$net/device") == */usb[0-9]*/* && ! -e $net/master && ! -e $net/wireless &&
   $(cat "$net/type") == 1 && $(cat "$net/address") != "$mac" ]] || {
    echo "Require a dedicated USB Ethernet adapter" >&2; exit 1; }
ip -j addr show dev "$dev" | python3 -I -c '
import json, sys
link, = json.load(sys.stdin)
if "UP" not in link["flags"] or any(a["scope"] != "link" for a in link["addr_info"]):
    sys.exit("Bring up an unused USB adapter with no assigned network")'
[[ -z $(ip -4 route show table all dev "$dev") && -z $(ip -6 route show default dev "$dev") ]] || exit 1
ns=eg-test-$$
before=$(cat "$net/address")
cleanup() {
    set +e
    for pid in $(ip netns pids "$ns"); do kill -TERM "$pid"; done
    if ip -n "$ns" link show dev "$dev" &>/dev/null; then
        ip -n "$ns" link set dev "$dev" down
        ip -n "$ns" addr flush dev "$dev"
        ip -n "$ns" link set dev "$dev" netns "$$"
    fi
    ip netns del "$ns"
    if [[ $(cat "$net/address") == "$before" ]]; then
        ip link set dev "$dev" up
    else
        echo "Adapter changed or unplugged. Check $dev." >&2
        exit 1
    fi
}
ip netns add "$ns"
trap cleanup EXIT
trap 'exit 130' INT TERM HUP
ip link set dev "$dev" netns "$ns"
run() { ip netns exec "$ns" "$@"; }
run ip link set lo up
run ip link set "$dev" up
run ip addr add 192.0.2.1/24 dev "$dev"
run ip -6 addr add 2001:db8:42::1/64 dev "$dev" nodad
if [[ $mode != offline ]]; then
    for ip in 1.1.1.1 8.8.8.8; do run ip addr add "$ip/32" dev lo; done
fi
if [[ $mode != no-dhcp ]]; then
    args=(--conf-file=/dev/null --keep-in-foreground --log-facility=- --log-dhcp --log-queries
        --pid-file= --bind-interfaces --interface="$dev" --except-interface=lo --no-resolv --no-hosts
        --leasefile-ro --dhcp-host="$mac,192.0.2.42" --dhcp-ignore=tag:!known
        --dhcp-range=192.0.2.0,static,255.255.255.0,10m --dhcp-option=6,192.0.2.1
        --host-record=gateway.test,192.0.2.1 --host-record=www.msftconnecttest.com,192.0.2.1
        --local=/#/ --enable-ra --dhcp-range=2001:db8:42::,ra-only,64,10m)
    if [[ $mode == no-gateway ]]; then args+=(--dhcp-option=3); else args+=(--dhcp-option=3,192.0.2.1); fi
    if [[ $mode == no-dns ]]; then args+=(--port=0); fi
    ip netns exec "$ns" dnsmasq "${args[@]}" &
    dns=$!
    sleep 1
    kill -0 "$dns"
fi
echo "Isolated $dev, $mode for $seconds seconds. Ctrl-C to restore."
ip netns exec "$ns" python3 -I -u peer.py "$dev" "$mode" "$seconds" &
peer=$!
if [[ $controlled == yes ]]; then
    # The verifier closes stdin after each case. Bound cleanup on a lost host.
    read -r -t "$seconds" _ || :
    kill -0 "$peer"
else
    wait "$peer"
fi
