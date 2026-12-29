#!/usr/bin/env bash
# Display a reproducible source ID even for uncommitted development builds.
set -euo pipefail
cd "$(dirname "$0")/.."
export LC_ALL=C
id=$(find src firmware -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum)
printf 'DEV %.8s\n' "${id^^}"
