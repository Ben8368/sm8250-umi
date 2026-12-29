#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Build a Recovery bundle with the existing Umi Linux 7.3.y port.
set -euo pipefail
if [[ $# != 3 || ${1:-} == --help || ${1:-} == -h ]]; then
    echo "Usage: $0 MAIN_BOOT_IMG FIRMWARE_ROOT NEW_OUTPUT_DIR" >&2
    [[ ${1:-} == --help || ${1:-} == -h ]] && exit 0
    exit 2
fi
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../.." && pwd)
boot=$(realpath -e -- "$1")
firmware=$(realpath -e -- "$2")
out=$(realpath -m -- "$3")
case $out in /mnt/*) echo 'Use a native Linux filesystem.' >&2; exit 2 ;; esac
[[ -d $firmware && ! -e $out && ! -L $3 ]] || exit 2
[[ -f $firmware/usr/lib/firmware/qcom/sm8250/a650_zap.mbn ]] || {
    echo 'Missing Umi a650_zap.mbn in FIRMWARE_ROOT.' >&2; exit 2;
}
mkdir -- "$out"
unset CSOT_GENERIC CSOT_LAB CSOT_TOUCH CSOT_AUDIO CSOT_MODEM CSOT_RX_PROFILE
# Check an explicit offline pin before building. Online selection is performed
# once by the shared kernel builder.
if [[ -n ${UMI_LINUX_PIN:-} ]]; then
    selection=$(bash "$repo/tools/build/kernel.sh" query auto)
    [[ $selection =~ ^7\.3\.[0-9]+$'\t'[a-f0-9]{40}$ ]] || {
        echo 'Recovery requires a final Linux 7.3.y commit.' >&2; exit 1;
    }
fi
UMI_KERNEL_VERSION=auto bash "$repo/tools/build/kernel.sh" "$boot" "$out/linux"
selection=$(< "$out/linux/kernel-source.tsv")
[[ $selection =~ ^7\.3\.[0-9]+$'\t'[a-f0-9]{40}$ ]] || exit 1
cp -- "$out/linux/kernel-source.tsv" "$out/selected-linux.tsv"
kernel="$out/linux/kernel-out"
release=$(< "$kernel/include/config/kernel.release")
[[ $release =~ ^7\.3\.[0-9]+-csot-sm8250$ ]] || exit 1
for symbol in CRYPTO_USER_API_HASH CRYPTO_SHA256 BTRFS_FS; do
    grep -qx "CONFIG_${symbol}=y" "$kernel/.config" || {
        echo "Recovery requires built-in CONFIG_${symbol}." >&2
        exit 1
    }
done
make -s -C "$out/linux/linux" O="$kernel" ARCH=arm64 \
    CROSS_COMPILE="${CROSS_COMPILE:-aarch64-linux-gnu-}" LOCALVERSION=-csot-sm8250 \
    -j"${JOBS:-$(nproc)}" INSTALL_MOD_PATH="$out/modules" INSTALL_MOD_STRIP=1 modules_install
rm -f -- "$out/modules/lib/modules/$release/build" "$out/modules/lib/modules/$release/source"
cp -- "$kernel/.config" "$kernel/System.map" "$out/modules/"
depmod -b "$out/modules" "$release"
unpack_bootimg --boot_img "$boot" --out "$out/donor" > "$out/donor-header.txt"
bash "$repo/distributions/fnos/scripts/build-initramfs.sh" \
    "$out/donor/ramdisk" "$out/modules" "$release" "$firmware" \
    "$out/initramfs-tree" "$out/initrd.img"
python3 -B "$repo/distributions/fnos/recovery/kernel_slot.py" \
    "$kernel" "$out/initrd.img" "$out/slot"
bash "$repo/distributions/fnos/recovery/build-installer.sh" "$out/umi-install"
python3 -B "$repo/distributions/fnos/recovery/build.py" build \
    "$out/slot" "$out/bundle" --installer "$out/umi-install"
printf 'Recovery bundle: %s\n' "$out/bundle"
