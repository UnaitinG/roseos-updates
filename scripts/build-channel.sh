#!/usr/bin/env bash
set -euo pipefail
[[ $EUID -ne 0 ]]
cd "$(dirname "$0")/.."
root=$PWD
cd packages/roseos-update-channel
makepkg --cleanbuild --clean
mapfile -t output < <(makepkg --packagelist)
[[ ${#output[@]} -eq 1 ]]
cd "$root"
./scripts/stage-release.sh "${output[0]}"
