#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Build a card candidate from committed files only. No hardware or publication.
set -euo pipefail
cd "$(dirname "$0")/.."
version=${1:-}
[[ $# == 1 && $version =~ ^[0-9]+\.[0-9]+\.[0-9]+(-rc[0-9]+)?$ && ${#version} -le 12 ]] ||
    { echo 'Usage: scripts/release-lume.sh 0.1.0-rc1' >&2; exit 2; }
[[ -z $(git status --porcelain) ]] || { echo 'Commit or set aside pending changes first' >&2; exit 1; }
rev=$(git rev-parse HEAD)
name=ethergull-lume-$version-${rev:0:8}
mkdir -p build
work=$(mktemp -d "$PWD/build/candidate.XXXXXXXX")
echo "Working directory: $work"
src=$work/$name
mkdir "$src"
git archive "$rev" | tar -x -C "$src"
printf '%s %s\n' "$version" "$rev" >"$src/RELEASE"
export KBUILD_BUILD_USER=ethergull KBUILD_BUILD_HOST=lume
export KBUILD_BUILD_TIMESTAMP="$(git show -s --format=%cD "$rev")"
export BR2_DL_DIR="${BR2_DL_DIR:-$src/build/buildroot-2026.11/dl}"
mkdir -p "$src"/build/{upstream,internet,dev}
# Optional cache of upstream archives. Build scripts check these against pins.
if [[ -n ${EG_ARCHIVES:-} ]]; then
    for path in br.tar.xz upstream/linux-6.18.71.tar.xz dev/{dropbear-2026.94.tar.bz2,sudo-1.9.17p2.tar.gz} \
        internet/{curl-8.23.0.tar.xz,mbedtls-3.6.7.tar.bz2} musl-1.2.6.tar.gz; do
        if [[ -f "$EG_ARCHIVES/$path" ]]; then cp "$EG_ARCHIVES/$path" "$src/build/$path"; fi
    done
fi
cd "$src"
scripts/build-lume.sh
scripts/test-lume.sh
scripts/pack-card.sh
