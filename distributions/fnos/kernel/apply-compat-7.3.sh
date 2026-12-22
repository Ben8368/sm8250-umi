#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Apply the ordered fnOS delta against the native Linux 7.3 interfaces.
set -euo pipefail
[[ $# == 2 ]] || exit 2
work=$(realpath -e -- "$1")
platform=$(realpath -e -- "$2")
here=$(cd -- "$(dirname -- "$0")" && pwd)
port="$here/patches/7.3"
trim="$platform/sources/trim-community-6e24d881/patches/kernel"
manifest="$work/trim-patches.tsv"
cd "$work"
read -r version revision < kernel-source.tsv
[[ $version == 7.3.* && $(git -C linux rev-parse HEAD) == "$revision" ]]
# Validate upstream inputs before changing the tree or replacing its manifest.
bash "$here/apply-upstream-backports.sh" --validate
: > "$manifest"

# Validate the entire immutable source inventory before changing the tree.
mapfile -t original < <(sed '/^#/d; /^$/d' "$trim/series")
original+=(trimafs-vm-arm64.patch 0075-fs-honor-fnos-legacy-faccessat-read-check.patch
           0078-btrfs-restore-abort-on-inode-update-failure.patch)
index=0
while IFS=$'\t' read -r name digest status reason; do
    [[ $index -lt ${#original[@]} && $name == "${original[index]}" && -n $reason ]]
    case "$name" in
        trimafs-vm-arm64.patch) source="$platform/sources/$name" ;;
        0075-fs-*|0078-btrfs-*) source="$here/$name" ;;
        *) source="$trim/$name" ;;
    esac
    [[ $status == rebased || $status == reviewed-skip ]]
    printf '%s  %s\n' "$digest" "$source" | sha256sum -c --status - || {
        printf '%s\t%s\tconflict\tSource digest mismatch\n' "$name" "$digest" >> "$manifest"
        exit 1
    }
    index=$((index + 1))
done < "$port/sources.tsv"
[[ $index == "${#original[@]}" ]]

# Each patch owns complete file diffs, so every patch can be preflighted
# against the prepared tree before the single all-or-nothing Git application.
declare -a patches=()
declare -A digests=()
while IFS= read -r line || [[ -n $line ]]; do
    [[ $line =~ ^([0-9a-f]{64})\ \ ([A-Za-z0-9._+-]+\.patch)$ ]] || {
        echo 'Invalid fnOS 7.3 series entry' >&2; exit 1;
    }
    expected=${BASH_REMATCH[1]} name=${BASH_REMATCH[2]}
    patch="$port/$name"
    [[ ! -v 'digests[$name]' && -f $patch && ! -L $patch ]] || {
        echo "Duplicate or missing fnOS 7.3 patch: $name" >&2; exit 1;
    }
    printf '%s  %s\n' "$expected" "$patch" | sha256sum -c --status - || {
        printf '%s\t%s\tconflict\t7.3 patch digest mismatch\n' "$name" "$expected" >> "$manifest"
        exit 1
    }
    patches+=("$patch")
    digests[$name]=$expected
done < "$port/series"
((${#patches[@]})) || { echo 'Empty fnOS 7.3 patch series' >&2; exit 1; }
for patch in "$port"/*.patch; do
    name=${patch##*/}
    [[ -v 'digests[$name]' ]] || { echo "Unlisted fnOS 7.3 patch: $name" >&2; exit 1; }
done
for patch in "${patches[@]}"; do
    name=${patch##*/}
    if ! git -C linux apply --check -- "$patch"; then
        printf '%s\t%s\tconflict\t7.3 native compatibility delta\n' "$name" "${digests[$name]}" >> "$manifest"
        exit 1
    fi
done
combined=$(mktemp "$work/.fnos-7.3.XXXXXX")
trap 'rm -f -- "$combined"' EXIT
cat "${patches[@]}" > "$combined"
if ! git -C linux apply --check -- "$combined" || ! git -C linux apply -- "$combined"; then
    series_digest=$(sha256sum < "$port/series")
    printf 'series\t%s\tconflict\t7.3 native compatibility delta\n' "${series_digest%% *}" >> "$manifest"
    exit 1
fi
cat "$port/sources.tsv" >> "$manifest"
for patch in "${patches[@]}"; do
    name=${patch##*/}
    printf '%s\t%s\tapplied\tNative 7.3 rebase; base v7.3.10 ea5adf2e9e933a41805de530979d773340ee0cc0\n' \
        "$name" "${digests[$name]}" >> "$manifest"
done

bash "$here/apply-upstream-backports.sh" "$work/linux" "$manifest"
