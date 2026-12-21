#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Use the same donor window and compression settings at preflight and packaging.
set -euo pipefail
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../.." && pwd)
packer="$repo/boot/formats/android-boot-v2/pack-abl-v2.py"
main_boot=$1
image=$2
output=$3
[[ ! -e $output && ! -L $output ]] || exit 2
kernel_limit=$(python3 - "$packer" "$main_boot" <<'PY_GZIP_WINDOW'
import runpy
import sys

with open(sys.argv[2], "rb") as stream:
    _, (kernel, ramdisk, _), _ = runpy.run_path(sys.argv[1])["layout"](stream.read(4096))
if ramdisk <= kernel:
    raise SystemExit("Invalid ABL kernel load window")
print(ramdisk - kernel)
PY_GZIP_WINDOW
)
gzip -n -9 -c -- "$image" > "$output"
if (( $(stat -c %s -- "$output") > kernel_limit )); then
    command -v libdeflate-gzip >/dev/null || {
        printf 'Kernel gzip exceeds the %s-byte ABL window. Install libdeflate-tools and rebuild.\n' "$kernel_limit" >&2
        exit 1
    }
    libdeflate-gzip -12 -c < "$image" > "$output"
fi
size=$(stat -c %s -- "$output")
printf 'ABL compressed kernel: %s of %s bytes\n' "$size" "$kernel_limit"
if (( size > kernel_limit )); then
    printf 'Kernel exceeds the donor ABL window by %d bytes. Check the linker and CONFIG_RELR against the last bootable build.\n' "$((size - kernel_limit))" >&2
    exit 1
fi
gzip -dc -- "$output" | cmp "$image" -
