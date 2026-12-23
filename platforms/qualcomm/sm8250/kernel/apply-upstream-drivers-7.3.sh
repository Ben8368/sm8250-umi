#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Apply the verified upstream driver fixes to the staged Umi 7.3.y tree.
set -euo pipefail
[[ $# == 2 ]] || exit 2
linux=$1
manifest=$2
port=$(cd -- "$(dirname -- "$0")" && pwd)
series="$port/patches/sm8250-7.3"

(
    cd "$series"
    sha256sum --check --strict --quiet upstream-drivers.series
)
while read -r digest name; do
    patch="$series/$name"
    if git -C "$linux" apply --reverse --check -- "$patch" 2>/dev/null; then
        status=already-present
    elif git -C "$linux" apply -- "$patch"; then
        status=applied
    else
        printf '%s\t%s\tconflict\tLinux upstream driver backport\n' "$name" "$digest" >> "$manifest"
        exit 1
    fi
    printf '%s\t%s\t%s\tLinux upstream driver backport\n' "$name" "$digest" "$status" >> "$manifest"
done < "$series/upstream-drivers.series"
