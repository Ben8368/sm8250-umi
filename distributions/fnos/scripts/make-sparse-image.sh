#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Convert a raw Umi rootfs image to a RAW-only Android sparse image for fastboot.
# Usage: make-sparse-image.sh ROOTFS_IMG [SPARSE_IMG]
set -euo pipefail

if (($# < 1 || $# > 2)); then
    echo "Usage: $0 ROOTFS_IMG [SPARSE_IMG]" >&2
    exit 2
fi

resolve() {
    local path=$1
    (cd -- "$(dirname -- "$path")" && printf '%s/%s\n' "$PWD" "$(basename -- "$path")")
}

raw=$(resolve "$1")
[[ -f $raw && ! -L $raw ]] || { echo "Not a regular image: $raw" >&2; exit 1; }
if [[ $raw == *.img ]]; then
    default=${raw%.img}.simg
else
    default=$raw.simg
fi
out=$(resolve "${2:-$default}")
[[ $out != "$raw" && ! -e $out && ! -L $out ]] ||
    { echo "Refusing to overwrite: $out" >&2; exit 1; }
command -v python3 >/dev/null 2>&1 || {
    echo 'python3 is required to create the Android sparse image.' >&2
    exit 1
}

trap 'rm -f -- "$out"' ERR
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
python3 "$script_dir/android_sparse_raw.py" "$raw" "$out"
trap - ERR

if [[ ${UMI_SPARSE_SKIP_HASH:-0} == 1 ]]; then
    # The native image publisher hashes this file in its final SHA256SUMS.
    printf 'sparse=%s bytes=%s\n' "$out" "$(wc -c < "$out")"
    exit 0
fi
if command -v sha256sum >/dev/null 2>&1; then
    digest=$(sha256sum "$out" | awk '{print $1}')
else
    digest=$(shasum -a 256 "$out" | awk '{print $1}')
fi
printf 'sparse=%s bytes=%s sha256=%s\n' "$out" "$(wc -c < "$out")" "$digest"
