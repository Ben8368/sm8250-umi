#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Apply the cumulative fnOS delta against the native Linux 7.3 interfaces.
set -euo pipefail
[[ $# == 2 ]] || exit 2
work=$(realpath -e -- "$1")
platform=$(realpath -e -- "$2")
here=$(cd -- "$(dirname -- "$0")" && pwd)
port="$here/patches/7.3"
trim="$platform/sources/trim-community-6e24d881/patches/kernel"
manifest="$work/trim-patches.tsv"
patch="$port/0001-fnos-compatibility.patch"
expected=f434a141ec8df7c548468f422a3db104c2da7df044ae487e0cfed5587fdbc42d
cd "$work"
read -r version revision < kernel-source.tsv
[[ $version == 7.3.* && $(git -C linux rev-parse HEAD) == "$revision" ]]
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
printf '%s  %s\n' "$expected" "$patch" | sha256sum -c --status -
if ! git -C linux apply --check -- "$patch" || ! git -C linux apply -- "$patch"; then
    printf '%s\t%s\tconflict\t7.3 native compatibility delta\n' "${patch##*/}" "$expected" >> "$manifest"
    exit 1
fi
cat "$port/sources.tsv" >> "$manifest"
printf '%s\t%s\tapplied\tNative 7.3 rebase; base v7.3.10 ea5adf2e9e933a41805de530979d773340ee0cc0\n' \
    "${patch##*/}" "$expected" >> "$manifest"
