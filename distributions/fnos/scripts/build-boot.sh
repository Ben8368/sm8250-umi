#!/usr/bin/env bash
# Only the native Image and qualified CSOT DTB from the SAME kernel build.
set -euo pipefail
if (($# != 5 && $# != 7)); then
    echo "Usage: $0 MAIN_BOOT KERNEL_OUT NEW_INITRD ROOT_UUID NEW_OUTPUT_DIR [ANDROID_DTBO_TABLE DTBO_INDEX]" >&2
    exit 2
fi
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../.." && pwd)
main_boot=$1
kdir=$(realpath -e -- "$2")
ramdisk=$3
uuid=$4
out=$5
rate=$(cat "$kdir/refresh")
[[ $rate == 90 ]]
krel=$(< "$kdir/include/config/kernel.release")
version=${krel%-csot-sm8250}
[[ $version =~ ^(6\.18|7\.3)\.(0|[1-9][0-9]*)$ && $krel == "$version-csot-sm8250" ]]
(cd "$kdir"; sha256sum -c SHA256SUMS)
mkdir -- "$out"
dtb="$kdir/boot-csot.dtb"
if (($# == 7)); then
    python3 "$repo/devices/xiaomi/umi/boot/abl/tools/check-installed-dtbo.py" "$6" "$7" "$dtb" --protect-live
fi
image="$kdir/arch/arm64/boot/Image"
packer="$repo/boot/formats/android-boot-v2/pack-abl-v2.py"
if [[ -n ${UMI_PREFLIGHT_KERNEL_GZ:-} ]]; then
    cp -- "$UMI_PREFLIGHT_KERNEL_GZ" "$out/Image.gz"
    gzip -dc -- "$out/Image.gz" | cmp "$image" -
else
    bash "$repo/distributions/fnos/scripts/compress-abl-kernel.sh" "$main_boot" "$image" "$out/Image.gz"
fi
boot="$out/boot-umi-csot-$version.img"
fs_args=()
if [[ ${UMI_NATIVE_BTRFS:-0} == 1 ]]; then fs_args+=(--native-btrfs); fi
# pack-abl-v2 checks exact v2 layout, root UUID and load-address overlap.
python3 "$packer" "$main_boot" "$out/Image.gz" "$ramdisk" "$dtb" "$boot" "$uuid" \
    --native-cmdline "$kdir/native-display-cmdline" "${fs_args[@]}"
unpack_bootimg --boot_img "$boot" --out "$out/verify" > "$out/verify.txt"
cmp "$out/Image.gz" "$out/verify/kernel"
cmp "$ramdisk" "$out/verify/ramdisk"
cmp "$dtb" "$out/verify/dtb"
grep -F "root=UUID=$uuid" "$out/verify.txt"
