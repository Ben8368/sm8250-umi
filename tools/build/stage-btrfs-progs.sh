#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Ubuntu 24.04 ships mkfs.btrfs without --subvol. Stage the Debian amd64
# package privately, without installing it or changing system alternatives.
set -euo pipefail
[[ $# == 1 && $(uname -m) == x86_64 ]] || {
    echo "Usage on Linux x86_64: bash $0 NEW_TOOL_DIR" >&2
    exit 2
}
target=$(realpath -m -- "$1")
[[ ! -e $target && ! -L $1 ]] || { echo "Use a new tool directory" >&2; exit 2; }
mkdir -p -- "$(dirname -- "$target")"
work=$(mktemp -d -- "$(dirname -- "$target")/.btrfs-tools.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
package=btrfs-progs_6.14-1_amd64.deb
# https://packages.debian.org/trixie/amd64/btrfs-progs/download
sha=ae3ab86d467b8b765ea1ea3e264c11a07a6f8a73e6b3df665c787d45b9b3491f
curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
    --retry 3 --max-time 120 --output "$work/$package" \
    "https://deb.debian.org/debian/pool/main/b/btrfs-progs/$package"
printf '%s  %s\n' "$sha" "$work/$package" | sha256sum -c -
dpkg-deb --extract "$work/$package" "$work/tools"
"$work/tools/usr/sbin/mkfs.btrfs" --version
"$work/tools/usr/bin/btrfs" --version
mv -Tn -- "$work/tools" "$target"
[[ ! -e $work/tools ]]
