#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Exercise the command with a fake RTC and no access to reboot tools.
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
sed -e 's|^flag=.*|flag=./flag|' -e 's|^exec /sbin/reboot$|echo reboot >> actions|' \
    -e 's|^sync$|echo sync >> actions|' firmware/overlay/usr/bin/eg-fel > "$tmp/request"
if grep -q '/sbin/reboot\|/sys/' "$tmp/request"; then exit 1; fi
cd "$tmp"
cat > cat <<'SH'
#!/bin/sh
read -r value < "$1"
case "$value" in
    efex) echo "${READBACK:-0x5a}" ;;
    *) echo "$value" ;;
esac
SH
chmod +x cat
request() { PATH=. /bin/sh request "$@"; }
if request; then exit 1; fi
echo 0x59 > flag
if request; then exit 1; fi
test "$(cat flag)" = 0x59
echo 0x0 > flag
if request extra; then exit 1; fi
test ! -e actions
if READBACK=0x0 request; then exit 1; fi
test "$(cat actions)" = sync
echo 0x0 > flag
: > actions
request
test "$(cat flag)" = efex
test "$(cat actions)" = "$(printf 'sync\nreboot')"
echo 'FEL command checks passed'
