#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
ssh-keygen -q -t ed25519 -N '' -f "$tmp/id"
read -r type key _ <"$tmp/id.pub"
parse() { experimental/lume/eg-ssh key "$tmp/ssh.pub"; }
printf '%s %s comment with spaces\r\n' "$type" "$key" >"$tmp/ssh.pub"
test "$(parse)" = "$type $key"
for bad in '' "$type short" "$type ${key%?}!" "command=foo $type $key" "ssh-rsa $key" \
    "$type $key"$'\n'"$type $key" "$type $key $(printf '%01025d' 0)"; do
    printf '%s\n' "$bad" >"$tmp/ssh.pub"
    if parse; then exit 1; fi
done
echo 'Single SSH key validation passed'
