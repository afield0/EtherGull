#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
gzip -dc out/rootfs.cpio.gz | (cd "$tmp"; cpio -idm --no-absolute-filenames \
    init 'bin/*' 'etc/*' 'lib/*' 'usr/lib/*' 'sbin/*' 'usr/bin/*' 'usr/sbin/*' 'usr/share/udhcpc/*' 'usr/share/ethergull/*')
test -x "$tmp/init"
test -x "$tmp/etc/init.d/S99ethergull"
grep -q 'ttyAS0 115200' "$tmp/etc/inittab"
grep -q '^VERSION_ID=2026.11$' "$tmp/etc/os-release"
test "$(grep '^auto ' "$tmp/etc/network/interfaces")" = 'auto lo'
run_arm() { qemu-arm -cpu cortex-a7 -L "$tmp" "$tmp/$1" "${@:2}"; }
run_arm bin/busybox uname -m
run_arm sbin/ip -V
run_arm usr/sbin/ethtool --version
run_arm usr/bin/gpiodetect --version
cat > "$tmp/test.c" <<'C'
#include <pcap/pcap.h>
#include <stdio.h>
int main(void) {
    puts(pcap_lib_version());
    return 0;
}
C
build/br/host/bin/arm-linux-gcc "$tmp/test.c" -o "$tmp/test" -lpcap
run_arm test
test -x "$tmp/etc/init.d/S00ethernet"
test -x "$tmp/usr/bin/eg-lcd"
for app in eg-fel eg-port-macs eg-profile eg-network eg-v6 eg-check eg-curl eg-internet udhcpc6 timeout; do test -x "$tmp/usr/bin/$app"; done
test -x "$tmp/usr/share/udhcpc/default.script.d/eg-lease"
run_arm bin/busybox --list > "$tmp/applets"
for tool in udhcpc6 timeout ntpd; do grep -x "$tool" "$tmp/applets"; done
test -s "$tmp/usr/share/ethergull/ca.pem"
run_arm usr/bin/eg-curl --version > "$tmp/version"
grep -q ' https' "$tmp/version"
cmp "$tmp/lib/modules/sunxi-stmmac.ko" build/modules/lib/modules/sunxi-stmmac.ko
grep -aq "vermagic=$(cat build/kernel/include/config/kernel.release) " "$tmp/lib/modules/sunxi-stmmac.ko"
test -x "$tmp/sbin/insmod"
run_arm usr/bin/eg-lcd raw > "$tmp/pattern.rgb"
python3 - "$tmp/pattern.rgb" <<'PY'
from pathlib import Path
import struct, sys
raw = Path(sys.argv[1]).read_bytes()
frame = struct.unpack(">76800H", raw)
assert frame[120*240+15:121*240:30] == (0xffff,0xffe0,0x07ff,0x07e0,0xf81f,0xf800,0x001f,0)
for y in range(320):
    assert frame[y*240] == frame[y*240+239] == 0xffff
    if 0 < y < 319:
        assert frame[y*240+1] == frame[y*240+238] == 0
assert set(frame[:240]+frame[-240:]) == {0xffff}
labels = {tuple(frame[y*240+x+i*240:y*240+x+i*240+33] for i in range(21))
          for x in [10,197] for y in [10,289]}
assert len(labels) == 4
print("LCD pattern OK: RGB565, bars, border, four distinct corners")
PY
