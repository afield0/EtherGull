#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu
cd "$(dirname "$0")/.."
dir=$(mktemp -d)
trap 'rm -rf -- "$dir"' EXIT
mkdir "$dir/eth0" "$dir/eth1"
sed "s|/sys/bus/platform/devices/3604000.board-io/chip_id|$dir/lab|g; s|/sys/class/net|$dir|g; s|/proc/device-tree|$dir/dt|g; s|/sys/class/sunxi_dump/dump|$dir/dump|g; s#> .*dump.* || return 1#> /dev/null || return 1#" firmware/overlay/usr/bin/eg-port-macs > "$dir/setup"
cat > "$dir/ip" <<'END'
#!/bin/sh
[ "$1 $2 $3 $5" = "link set dev address" ] || exit 2
case "$MOCK_IP" in
    ok) echo "$6" > "$NET/$4/address";;
    ignore) exit 0;;
    *) exit 1;;
esac
END
chmod +x "$dir/ip"
export PATH="$dir:$PATH" NET="$dir" MOCK_IP=fail
addr=2c:cc:49:c7:b0:1a
echo "$addr" > "$dir/eth0/address"
echo 12:00:bc:78:99:ed > "$dir/eth1/address"
sh "$dir/setup"
echo "$addr" > "$dir/eth1/address"
if sh "$dir/setup"; then exit 1; fi
if MOCK_IP=ignore sh "$dir/setup"; then exit 1; fi
MOCK_IP=ok sh "$dir/setup"
test "$(cat "$dir/eth1/address")" = 3e:cc:49:c7:b0:1a
test "$(cat "$dir/eth0/address")" = "$addr"
sh "$dir/setup"
for port in eth0 eth1; do echo 02:00:00:11:22:33 > "$dir/$port/address"; done
MOCK_IP=ok sh "$dir/setup"
test "$(cat "$dir/eth1/address")" = 12:00:00:11:22:33
echo "Distinct, duplicate, local and failed MAC assignment tests passed"

mkdir -p "$dir/dt/soc@3000000/sid@3006000/chipid"
echo '0x03006200: 0x00000000 0x00000000 0x00000000 0x00000000' > "$dir/dump"
sh "$dir/setup"
echo '0x03006200: 0x12345678 0x90abcdef 0x11223344 0x55667788' > "$dir/dump"
if MOCK_IP=ignore sh "$dir/setup"; then exit 1; fi
MOCK_IP=ok sh "$dir/setup"
a=$(cat "$dir/eth0/address")
b=$(cat "$dir/eth1/address")
case $a in ?[26ae]:*:[0-9a-f][02468ace]) ;; *) exit 1;; esac
test "${a%:*}" = "${b%:*}"
test "$((0x${a##*:} + 1))" = "$((0x${b##*:}))"
sh "$dir/setup"
echo '0x03006200: 0x12345678 0x90ABCDEF 0x11223344 0x55667789' > "$dir/dump"
MOCK_IP=ok sh "$dir/setup"
test "$(cat "$dir/eth0/address")" != "$a"
echo "T153 ID stability, unicast port pairing and distinct board tests passed"

echo 1234567890abcdef1122334455667788 > "$dir/lab"
MOCK_IP=ok sh "$dir/setup"
test "$(cat "$dir/eth0/address")" = "$a"
test "$(cat "$dir/eth1/address")" = "$b"
for invalid in 00000000000000000000000000000000 ffffffffffffffffffffffffffffffff not-a-chip-id; do
    echo "$invalid" > "$dir/lab"
    sh "$dir/setup"
    test "$(cat "$dir/eth0/address")" = "$a"
done
echo "Lab and vendor chip ID sources yield the same MAC pair"
