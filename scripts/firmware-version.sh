#!/usr/bin/env bash
# Display a reproducible source ID even for uncommitted development builds.
set -euo pipefail
cd "$(dirname "$0")/.."
export LC_ALL=C
if [[ -f RELEASE ]]; then
    read -r version revision extra < RELEASE
    [[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+(-rc[0-9]+)?$ &&
       $revision =~ ^[0-9a-f]{40}$ && -z $extra && ${#version} -le 12 ]] || {
        echo 'Invalid release metadata' >&2
        exit 1
    }
    printf '%s %.8s\n' "$version" "$revision"
    exit 0
fi
id=$(find src firmware -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum)
printf 'DEV %.8s\n' "${id^^}"
