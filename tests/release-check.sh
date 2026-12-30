#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
mkdir build
touch RELEASE build/card
printf '%s\0' '-----BEGIN RSA PRIVATE ''KEY-----' >build/ram
scan() { python3 -B "$root/scripts/check-release.py" build/ram build/card; }
scan
printf '%s\n' '-----BEGIN OPENSSH PRIVATE ''KEY-----' >build/ram
if scan 2>/dev/null; then exit 1; fi
: >build/ram
touch ssh.pub
if scan 2>/dev/null; then exit 1; fi
echo 'Release key checks passed'
