#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Apply reviewed upstream fixes after the fnOS compatibility series.
set -euo pipefail
if [[ $# == 1 && $1 == --validate ]]; then
    validate_only=1
    manifest=
elif [[ $# == 2 ]]; then
    validate_only=0
    linux=$(realpath -e -- "$1")
    manifest=$2
else
    echo "Usage: $0 --validate | LINUX_DIR MANIFEST" >&2
    exit 2
fi
port=$(cd -- "$(dirname -- "$0")/patches/7.3" && pwd)
declare -a patches=()
declare -A digests=()

while IFS= read -r line || [[ -n $line ]]; do
    [[ $line =~ ^([0-9a-f]{64})\ \ ([A-Za-z0-9._+-]+\.patch)$ ]] || {
        echo 'Invalid upstream backport series entry' >&2; exit 1;
    }
    digest=${BASH_REMATCH[1]} name=${BASH_REMATCH[2]}
    patch="$port/upstream-7.4/$name"
    [[ ! -v 'digests[$name]' && -f $patch && ! -L $patch ]] || {
        echo "Duplicate or missing upstream backport: $name" >&2; exit 1;
    }
    actual=$(sha256sum < "$patch")
    if [[ ${actual%% *} != "$digest" ]]; then
        echo "Upstream backport digest mismatch: $name" >&2
        if [[ -n $manifest ]]; then
            printf '%s\t%s\tconflict\tUpstream backport digest mismatch\n' "$name" "${actual%% *}" >> "$manifest"
        fi
        exit 1
    fi
    patches+=("$patch")
    digests[$name]=$digest
done < "$port/upstream-7.4.series"
(("${#patches[@]}" > 0)) || { echo 'Empty upstream backport series' >&2; exit 1; }
((validate_only == 0)) || exit 0

# These patches touch independent files, so check the entire series first.
declare -a statuses=()
for patch in "${patches[@]}"; do
    name=${patch##*/}
    if git -C "$linux" apply --reverse --check -- "$patch" 2>/dev/null; then
        statuses+=(already-present)
    elif git -C "$linux" apply --check -- "$patch"; then
        statuses+=(applied)
    else
        printf '%s\t%s\tconflict\tUpstream backport context mismatch\n' "$name" "${digests[$name]}" >> "$manifest"
        exit 1
    fi
done
for index in "${!patches[@]}"; do
    patch=${patches[index]} name=${patches[index]##*/}
    if [[ ${statuses[index]} == applied ]]; then
        git -C "$linux" apply -- "$patch"
    fi
    printf '%s\t%s\t%s\tLinux 7.4 upstream backport\n' "$name" "${digests[$name]}" "${statuses[index]}" >> "$manifest"
done
