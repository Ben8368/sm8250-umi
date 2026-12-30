#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Build a Recovery bundle with the existing Umi Linux 7.3.y port.
set -euo pipefail
if [[ $# != 4 || ${1:-} == --help || ${1:-} == -h ]]; then
    echo "Usage: $0 MAIN_BOOT_IMG ARM64_BUSYBOX BUSYBOX_SHA256 NEW_OUTPUT_DIR" >&2
    [[ ${1:-} == --help || ${1:-} == -h ]] && exit 0
    exit 2
fi
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../.." && pwd)
boot=$(realpath -e -- "$1")
busybox=$(realpath -e -- "$2")
busybox_sha=$3
out=$(realpath -m -- "$4")
case $out in /mnt/*) echo 'Use a native Linux filesystem.' >&2; exit 2 ;; esac
[[ $busybox_sha =~ ^[0-9a-f]{64}$ && ! -e $out && ! -L $4 ]] || exit 2
mkdir -- "$out"
python3 -B "$repo/distributions/fnos/recovery/build.py" initramfs "$busybox" "$busybox_sha" "$out/initrd.img"
unset CSOT_GENERIC CSOT_LAB CSOT_TOUCH CSOT_AUDIO CSOT_MODEM CSOT_RX_PROFILE
# Check an explicit offline pin before building. Online selection is performed
# once by the shared kernel builder.
if [[ -n ${UMI_LINUX_PIN:-} ]]; then
    selection=$(bash "$repo/tools/build/kernel.sh" query auto)
    [[ $selection =~ ^7\.3\.[0-9]+$'\t'[a-f0-9]{40}$ ]] || {
        echo 'Recovery requires a final Linux 7.3.y commit.' >&2; exit 1;
    }
fi
CSOT_RECOVERY=1 UMI_KERNEL_VERSION=auto bash "$repo/tools/build/kernel.sh" "$boot" "$out/linux"
selection=$(< "$out/linux/kernel-source.tsv")
[[ $selection =~ ^7\.3\.[0-9]+$'\t'[a-f0-9]{40}$ ]] || exit 1
cp -- "$out/linux/kernel-source.tsv" "$out/selected-linux.tsv"
kernel="$out/linux/recovery-out"
release=$(< "$kernel/include/config/kernel.release")
[[ $release =~ ^7\.3\.[0-9]+-csot-recovery$ ]] || exit 1
python3 -B "$repo/distributions/fnos/recovery/kernel_slot.py" \
    "$kernel" "$out/initrd.img" "$out/slot" --busybox-sha256 "$busybox_sha"
bash "$repo/distributions/fnos/recovery/build-installer.sh" "$out/umi-install"
bash "$repo/distributions/fnos/recovery/build-menu.sh" "$out/umi-menu"
python3 -B "$repo/distributions/fnos/recovery/build.py" build \
    "$out/slot" "$out/bundle" --installer "$out/umi-install" --menu "$out/umi-menu"
printf 'Recovery bundle: %s\n' "$out/bundle"
