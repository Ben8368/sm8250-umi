#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Validate the pinned donor and target modules before extracting the ISO.
set -euo pipefail
scripts=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source "$scripts/../../../platforms/qualcomm/sm8250/kernel/source.sh"
boot=$1
kernel=$2
release=$(< "$kernel/include/config/kernel.release")
printf '%s  %s\n' "$umi_boot_donor_sha256" "$boot" | sha256sum -c -
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
unpack_bootimg --boot_img "$boot" --out "$tmp" > "$tmp/header"
gzip -dc -- "$tmp/ramdisk" | cpio --quiet -it |
    awk -F/ '/^(\.\/)?usr\/lib\/modules\/6\.18\.52-current-sm8250\/kernel\/.*\.ko$/ {print $NF}' |
    sort -u > "$tmp/modules"
test -s "$tmp/modules"
bash "$scripts/resolve-initramfs-modules.sh" "$kernel" "$release" < "$tmp/modules" >/dev/null
printf 'initramfs preflight: %d donor modules resolved for %s\n' "$(wc -l < "$tmp/modules")" "$release"
if grep -Eq '^CONFIG_VIDEO_QCOM_IRIS=[ym]$' "$kernel/.config"; then
    required=(meson ninja pkg-config glslangValidator patch)
    if [[ $(uname -m) == x86_64 ]]; then
        required+=(aarch64-linux-gnu-gcc aarch64-linux-gnu-g++)
        export PKG_CONFIG_LIBDIR=/usr/lib/aarch64-linux-gnu/pkgconfig:/usr/share/pkgconfig
    fi
    for tool in "${required[@]}"; do
        command -v "$tool" >/dev/null || { echo "Missing Iris build dependency: $tool" >&2; exit 1; }
    done
    pkg-config --print-errors --exists libva libdrm egl glesv2 gbm vulkan
fi
bash "$scripts/compress-abl-kernel.sh" "$boot" "$kernel/arch/arm64/boot/Image" "${3:-$tmp/Image.gz}"
