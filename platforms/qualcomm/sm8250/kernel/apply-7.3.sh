#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Apply the Umi SoC adaptations and verify the two upstream fixes whose context changed.
set -euo pipefail
[[ $# == 2 ]] || exit 2
linux=$1
manifest=$2
port=$(cd -- "$(dirname -- "$0")" && pwd)
series="$port/patches/sm8250-7.3"
old="$port/patches/sm8250-6.18"
for patch in "$series/0056-fastrpc-cdsp-sdsp-heap.patch" \
             "$old/0074-ASoC-qcom-sm8250-rebase-tdm-on-common-sdw.patch" \
             "$series/0079-ufs-ah8-upstream-context.patch" \
             "$series/0081-sched-active-balance-upstream-context.patch"; do
    name=${patch##*/}
    digest=$(sha256sum < "$patch"); digest=${digest%% *}
    if git -C "$linux" apply --reverse --check "$patch" 2>/dev/null; then
        status=already-present
    elif [[ $name == 0056-* || $name == 0074-* ]] && git -C "$linux" apply "$patch"; then
        status=applied
    else
        printf '%s\t%s\tconflict\t7.3 platform change\n' "$name" "$digest" >> "$manifest"
        exit 1
    fi
    printf '%s\t%s\t%s\t7.3 platform change\n' "$name" "$digest" "$status" >> "$manifest"
done
