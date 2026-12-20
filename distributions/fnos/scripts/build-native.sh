#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Offline disk-image assembly only. No partition or device is ever flashed.
set -euo pipefail
debug=0
local_debug=0
case ${1:-} in
    --debug) debug=1; shift ;;
    --local-debug) debug=1; local_debug=1; shift ;;
esac
# A locally built package is an ordinary native image input. Keep the old
# option as an alias for existing callers, without a separate image workflow.
for arg in "$@"; do
    if [[ $arg == --local-package ]]; then debug=1; local_debug=1; fi
done
if [[ ${1:-} == --help || ${1:-} == -h || $# -lt 5 ]]; then
    if (( local_debug )); then
        echo 'Usage: ./distributions/fnos/fnos.sh native FNOS_ISO_TRIMFS_TGZ MAIN_BOOT_IMG FIRMWARE_TAR FIRMWARE_SHA256 NEW_OUTPUT_DIR [lineage-latest all | STOCK_DTBO DTBO_INDEX] --local-package PACKAGE --source SHA --linux-commit SHA --profile PROFILE --package-sha256 SHA256'
    elif (( debug )); then
        echo 'Usage: ./distributions/fnos/fnos.sh native-debug FNOS_ISO_TRIMFS_TGZ MAIN_BOOT_IMG FIRMWARE_TAR FIRMWARE_SHA256 NEW_OUTPUT_DIR [lineage-latest all | STOCK_DTBO DTBO_INDEX] --source SHA --profile PROFILE --run-id ID --run-attempt N --package-sha256 SHA256 --source-repo OWNER/REPO [--source-branch main]'
    else
        echo 'Usage: ./distributions/fnos/fnos.sh native FNOS_ISO_TRIMFS_TGZ MAIN_BOOT_IMG FIRMWARE_TAR FIRMWARE_SHA256 NEW_OUTPUT_DIR [--version auto|6.18.x|7.3.x] [--repo OWNER/REPO]'
    fi
    if [[ ${1:-} == --help || ${1:-} == -h ]]; then exit 0; fi
    exit 2
fi
(( EUID == 0 )) || { echo 'Use root on Linux (numeric owners, ACLs, xattrs).' >&2; exit 1; }
scripts=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
repo=$(cd -- "$scripts/../../.." && pwd)
base=$1
boot=$(realpath -e -- "$2")
firmware=$(realpath -e -- "$3")
firmware_sha=$4
[[ ! -L $5 ]] || exit 2
output=$(realpath -m -- "$5")
shift 5
[[ ! -e $output && -f $boot && -f $firmware && $firmware_sha =~ ^[0-9a-f]{64}$ ]] || exit 2
export FNOS_PYTHON=${FNOS_PYTHON:-/usr/bin/python3}
export LIBGUESTFS_BACKEND=${LIBGUESTFS_BACKEND:-direct}
export LIBGUESTFS_BACKEND_SETTINGS=${LIBGUESTFS_BACKEND_SETTINGS:-force_tcg}
lineage=1
# The optional positional pair is kept for the historical readback workflow.
if (( debug )) && [[ $# -gt 0 && $1 != --* ]]; then
    [[ $# -ge 2 ]] || { echo 'A DTBO selector requires an index or all.' >&2; exit 2; }
    dtbo=$1
    dtbo_index=$2
    shift 2
    if [[ $dtbo == lineage-latest && $dtbo_index == all ]]; then
        :
    elif [[ $dtbo != lineage-latest && $dtbo_index =~ ^(0|[1-9][0-9]*)$ ]]; then
        lineage=0
        dtbo=$(realpath -e -- "$dtbo")
        [[ -f $dtbo ]] || exit 2
    else
        echo 'Select either lineage-latest all or a local DTBO and numeric active index.' >&2
        exit 2
    fi
fi
case ${FNOS_OFFLINE:-0} in
    0) ;;
    1)
        if (( ! local_debug || lineage )) || [[ $base == - || ! -f $base ]] \
            || [[ ! -f ${UMI_RAID_GLIBC_DEB:-} || ! -f ${UMI_BLUEZ_DEB:-} || ! -f ${UMI_REGDB_DEB:-} ]]; then
            echo 'FNOS_OFFLINE requires local kernel, ISO, DTBO, RAID glibc, BlueZ and wireless-regdb inputs, plus UMI_QCOM_VA_SOURCE for Iris.' >&2
            exit 2
        fi ;;
    *) echo 'FNOS_OFFLINE must be 0 or 1.' >&2; exit 2 ;;
esac
if [[ -n ${UMI_MEDIASRV_FFMPEG_ARCHIVE:-} ]]; then
    echo 'UMI_MEDIASRV_FFMPEG_ARCHIVE requested a legacy preload incompatible with the pinned donor. Use UMI_FFMPEG_ARCHIVE for standalone FFmpeg.' >&2
    exit 2
fi
parent=$(dirname -- "$output")
mkdir -p -- "$parent"
scratch=$(mktemp -d -- "$parent/.umi-native.XXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
mkdir -- "$scratch/staged"
kernel=$scratch/kernel
if (( ! lineage )); then
    cp -- "$dtbo" "$scratch/dtbo.img"
fi
if (( debug )); then
    if (( local_debug )); then
        "$FNOS_PYTHON" -B "$repo/tools/build/kernel-release.py" fetch-local "$kernel" "$@"
        package_record=local-build.json
        provenance=kernel-local-build.json
    else
        "$FNOS_PYTHON" -B "$repo/tools/build/kernel-release.py" fetch-candidate "$kernel" "$@"
        package_record=candidate.json
        provenance=kernel-candidate.json
    fi
else
    "$FNOS_PYTHON" -B "$repo/tools/build/kernel-release.py" fetch "$kernel" "$@"
    package_record=promotion.json
    provenance=kernel-promotion.json
fi
if (( local_debug )); then
    release=$(< "$kernel/include/config/kernel.release")
    for module in fs/nfsd/nfsd.ko net/openvswitch/openvswitch.ko; do
        path=$kernel/lib/modules/$release/kernel/$module
        magic=$(modinfo -F vermagic "$path")
        [[ ${magic%% *} == "$release" ]] || { echo "Invalid vermagic for $module" >&2; exit 1; }
        sha256sum -- "$path"
    done
fi
if (( lineage )); then
    dtbo_index=all
    "$FNOS_PYTHON" -B "$repo/tools/device/lineage-dtbo.py" "$scratch"
fi
# build-boot.sh also compares this kernel DTB byte-for-byte with the packed DTB.
"$FNOS_PYTHON" -B "$repo/devices/xiaomi/umi/boot/abl/tools/check-installed-dtbo.py" \
    "$scratch/dtbo.img" "$dtbo_index" "$kernel/boot-csot.dtb" --protect-live
base=$(realpath -e -- "$base")
staged=$scratch/staged
"$FNOS_PYTHON" -B "$scripts/native-rootfs.py" verify-source "$base"
# Build directly from the pinned ISO userland. Keep /dev as a mountpoint; the
# initramfs supplies the live devtmpfs before switching root.
tar --numeric-owner --xattrs --xattrs-include='*' --acls --selinux \
    --exclude='./dev/*' --exclude='dev/*' -xzpf "$base" -C "$staged"
uuid=$(uuidgen -r | tr '[:upper:]' '[:lower:]')
bash "$scripts/apply-files.sh" "$staged"
native_packages=()
if (( local_debug )); then
    local_profile=$("$FNOS_PYTHON" -c 'import json, sys; print(json.load(open(sys.argv[1]))["profile"])' "$kernel/$package_record")
    case $local_profile in
        csot-audio|csot-touch-audio) native_packages+=(--audio) ;;
        csot-touch-audio-lte)
            bash "$repo/devices/xiaomi/umi/userspace/modem/build.sh" "$scratch/modem-bin"
            native_packages+=(--audio --modem-bin "$scratch/modem-bin") ;;
    esac
fi
if [[ -n ${UMI_RAID_GLIBC_DEB:-} ]]; then
    native_packages+=(--raid-glibc "$(realpath -e -- "$UMI_RAID_GLIBC_DEB")")
fi
if [[ -n ${UMI_BLUEZ_DEB:-} ]]; then
    native_packages+=(--bluez-deb "$(realpath -e -- "$UMI_BLUEZ_DEB")")
fi
if [[ -n ${UMI_REGDB_DEB:-} ]]; then
    native_packages+=(--regdb-deb "$(realpath -e -- "$UMI_REGDB_DEB")")
fi
if grep -Eq '^CONFIG_VIDEO_QCOM_IRIS=[ym]$' "$kernel/.config"; then
    if [[ -n ${UMI_QCOM_VA_SOURCE:-} ]]; then
        qcom_va_source=$(realpath -e -- "$UMI_QCOM_VA_SOURCE")
    else
        [[ ${FNOS_OFFLINE:-0} != 1 ]] || { echo 'Offline Iris builds require UMI_QCOM_VA_SOURCE.' >&2; exit 2; }
        qcom_va_source=$scratch/qcom-va-source.tar.gz
        curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
            --retry 3 --max-time 120 --output "$qcom_va_source" \
            'https://deb.debian.org/debian/pool/main/q/qcom-va-driver/qcom-va-driver_1.1.0.orig.tar.gz'
    fi
    bash "$repo/devices/xiaomi/umi/userspace/qcom-va/build.sh" "$qcom_va_source" "$scratch/qcom-va" \
        | tee "$scratch/qcom-va-build.log"
    native_packages+=(--qcom-va-dir "$scratch/qcom-va")
fi
"$FNOS_PYTHON" -B "$scripts/native-rootfs.py" prepare "$staged" "$base" "$firmware" "$firmware_sha" "$uuid" "${native_packages[@]}"
ffmpeg_verify=()
if [[ -n ${UMI_FFMPEG_ARCHIVE:-} ]]; then
    ffmpeg_verify=(--require-ffmpeg)
    ffmpeg_dir=$staged/usr/local/libexec/umi-ffmpeg
    install -d -m755 -- "$(dirname -- "$ffmpeg_dir")"
    bash "$repo/devices/xiaomi/umi/userspace/ffmpeg/build-venus-tools.sh" \
        "$(realpath -e -- "$UMI_FFMPEG_ARCHIVE")" "$ffmpeg_dir" | tee "$scratch/ffmpeg-venus-build.log"
    install -m644 "$ffmpeg_dir/ffmpeg-venus.json" "$staged/etc/umi-build/ffmpeg-venus.json"
fi
if (( debug )); then
    install -m644 /dev/null "$staged/etc/umi-build/usb-full-journal"
fi
install -m644 "$kernel/$package_record" "$staged/etc/umi-build/$provenance"
if (( lineage )); then
    install -m644 "$scratch/lineage-dtbo.json" "$staged/etc/umi-build/lineage-dtbo.json"
else
    dtbo_sha=$(sha256sum < "$scratch/dtbo.img")
    printf 'dtbo_index=%s\ndtbo_sha256=%s\n' "$dtbo_index" "${dtbo_sha%% *}" > "$staged/etc/umi-build/stock-dtbo.txt"
fi
result=$scratch/output
mkdir -- "$result"
if [[ -d $scratch/qcom-va ]]; then
    install -m644 -- "$scratch/qcom-va/build.json" "$result/qcom-va-build.json"
    install -m644 -- "$scratch/qcom-va-build.log" "$result/qcom-va-build.log"
fi
UMI_NATIVE_BTRFS=1 bash "$scripts/build-boot-pair.sh" "$boot" "$staged" "$uuid" "$scratch/boot-work" "$scratch/kernel"
release=$(< "$kernel/include/config/kernel.release")
modules=$(realpath -m -- "$staged/lib/modules/$release")
[[ $modules == "$staged/"* && ! -e $modules && ! -L $modules ]]
mkdir -p -- "$modules"
rsync -a --chown=0:0 -- "$kernel/lib/modules/$release/" "$modules/"
if [[ -f $modules/extra/openzfs/zfs.ko ]]; then
    printf 'zfs\n' > "$staged/etc/modules-load.d/90-umi-openzfs.conf"
fi
mv -- "$scratch/boot-work/boot/"boot-umi-*.img "$result/boot.img"
bash "$scripts/assemble-rootfs.sh" "$staged" btrfs "$uuid" "$result/rootfs.img"
"$FNOS_PYTHON" -B "$scripts/native-rootfs.py" seed-subvolumes "$result/rootfs.img" "$uuid"
btrfs check --readonly "$result/rootfs.img"
UMI_NATIVE_BTRFS=1 bash "$scripts/verify-release.sh" "$result/boot.img" "$result/rootfs.img" "$kernel"
"$FNOS_PYTHON" -B "$scripts/native-rootfs.py" verify "$result/rootfs.img" "$kernel" "$uuid" "${ffmpeg_verify[@]}" | tee "$result/rootfs-verify.log"
bash "$scripts/make-sparse-image.sh" "$result/rootfs.img" "$result/rootfs.simg"
if (( lineage )); then
    cp -- "$scratch/dtbo.img" "$result/"
else
    cp -- "$dtbo" "$result/dtbo.img"
    cp -- "$staged/etc/umi-build/stock-dtbo.txt" "$result/"
fi
if (( ! debug )); then
    cp -- "$kernel/$package_record" "$result/$provenance"
fi
install -m644 "$repo/docs/flash-acceptance.md" "$result/FLASH.md"
install -m644 "$repo/tools/verify/collect-boot-evidence.sh" "$result/collect-boot-evidence.sh"
install -m644 "$repo/tools/verify/check-umi-usb.py" "$result/check-umi-usb.py"
cp -- "$staged/etc/umi-build/"*.json "$result/"
checksum_files=(boot.img rootfs.img rootfs.simg FLASH.md collect-boot-evidence.sh check-umi-usb.py
    "$provenance" firmware.json rootfs-policy.json rootfs-verify.log)
if [[ -n ${UMI_FFMPEG_ARCHIVE:-} ]]; then
    cp -- "$scratch/ffmpeg-venus-build.log" "$result/"
    checksum_files+=(ffmpeg-venus-build.log ffmpeg-venus.json)
fi
if (( lineage )); then checksum_files+=(dtbo.img lineage-dtbo.json); else checksum_files+=(dtbo.img stock-dtbo.txt); fi
(cd "$result"; sha256sum "${checksum_files[@]}" > SHA256SUMS)
mv -Tn -- "$result" "$output"
[[ ! -e $result ]] || { echo "Output already exists: $output" >&2; exit 1; }
if (( local_debug )); then
    printf 'Native fnOS image pair (local build): %s\n' "$output"
elif (( debug )); then
    printf 'Local native fnOS debug image pair (CI candidate, static checks only): %s\n' "$output"
else
    printf 'Unaccepted native fnOS image pair (static checks only): %s\n' "$output"
fi
printf 'Install and verify using %s/FLASH.md\n' "$output"
