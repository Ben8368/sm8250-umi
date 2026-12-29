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
case ${UMI_PARALLEL_ASSEMBLY:-1} in
    0|1) ;;
    *) echo 'UMI_PARALLEL_ASSEMBLY must be 0 or 1.' >&2; exit 2 ;;
esac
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
if [[ $(LC_ALL=C mkfs.btrfs --help 2>&1) != *--subvol* ]]; then
    echo 'Native fnOS requires mkfs.btrfs with --rootdir and --subvol support.' >&2
    exit 1
fi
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
        if [[ ! -f ${UMI_FFMPEG_ARCHIVE:-} ]]; then
            echo 'FNOS_OFFLINE requires UMI_FFMPEG_ARCHIVE.' >&2; exit 2
        fi
        if (( ! local_debug || lineage )) || [[ $base == - || ! -f $base ]] \
            || [[ ! -f ${UMI_RAID_GLIBC_DEB:-} || ! -f ${UMI_BLUEZ_DEB:-} || ! -f ${UMI_REGDB_DEB:-} || ! -d ${UMI_QCA6390_FIRMWARE_DIR:-} ]]; then
            echo 'FNOS_OFFLINE requires local kernel, ISO, DTBO, RAID glibc, BlueZ, wireless-regdb and QCA6390 firmware inputs, plus UMI_QCOM_VA_SOURCE for Iris and UMI_FFMPEG_ARCHIVE.' >&2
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
result=$scratch/output
mkdir -- "$result"
printf 'stage\tseconds\texit_code\n' > "$result/build-timings.tsv"
timed_stage() {
    local name=$1 start=$SECONDS status=0
    shift
    "$@" || status=$?
    printf '%s\t%s\t%s\n' "$name" "$((SECONDS - start))" "$status" >> "$result/build-timings.tsv"
    printf 'Stage %s: %ss (exit %s)\n' "$name" "$((SECONDS - start))" "$status"
    return "$status"
}
boot_pid=
hash_pid=
cleanup() {
    # Keep the shared staging directory alive until the background reader exits.
    if [[ -n $boot_pid ]]; then wait "$boot_pid" || :; fi
    if [[ -n $hash_pid ]]; then wait "$hash_pid" || :; fi
    rm -rf -- "$scratch"
}
hash_rootfs() {
    (cd "$result"; sha256sum rootfs.img > "$scratch/rootfs.sha256")
}
trap cleanup EXIT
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
export UMI_PREFLIGHT_KERNEL_GZ="$scratch/Image.gz"
timed_stage preflight bash "$scripts/preflight-initramfs.sh" "$boot" "$kernel" "$UMI_PREFLIGHT_KERNEL_GZ"
if (( lineage )); then
    dtbo_index=all
    dtbo_cache=()
    if [[ -n ${UMI_LINEAGE_DTBO_CACHE:-} ]]; then
        dtbo_cache+=(--cache "$UMI_LINEAGE_DTBO_CACHE")
    fi
    "$FNOS_PYTHON" -B "$repo/tools/device/lineage-dtbo.py" "$scratch" "${dtbo_cache[@]}"
fi
# build-boot.sh also compares this kernel DTB byte-for-byte with the packed DTB.
"$FNOS_PYTHON" -B "$repo/devices/xiaomi/umi/boot/abl/tools/check-installed-dtbo.py" \
    "$scratch/dtbo.img" "$dtbo_index" "$kernel/boot-csot.dtb" --protect-live
if [[ $base == - ]]; then
    base=$("$FNOS_PYTHON" -B "$repo/tools/source/stage_fnos_userland.py" --locked)
fi
base=$(realpath -e -- "$base")
staged=$scratch/staged
uuid=$(uuidgen -r | tr '[:upper:]' '[:lower:]')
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
    timed_stage qcom_va "$FNOS_PYTHON" -B "$scripts/native_qcom_va_cache.py" "$scratch/qcom-va" \
        | tee "$scratch/qcom-va-build.log"
    native_packages+=(--qcom-va-dir "$scratch/qcom-va")
fi
timed_stage rootfs_prepare "$FNOS_PYTHON" -B "$scripts/native-rootfs.py" prepare "$staged" "$base" "$firmware" "$firmware_sha" "$uuid" "${native_packages[@]}"
ffmpeg_archive=${UMI_FFMPEG_ARCHIVE:-$scratch/ffmpeg-source.tar.gz}
if [[ -z ${UMI_FFMPEG_ARCHIVE:-} ]]; then
    bash "$repo/tools/source/fetch.sh" ffmpeg "$ffmpeg_archive"
fi
ffmpeg_dir=$staged/usr/local/libexec/umi-ffmpeg
install -d -m755 -- "$(dirname -- "$ffmpeg_dir")"
timed_stage ffmpeg bash "$repo/devices/xiaomi/umi/userspace/ffmpeg/build-ffmpeg.sh" \
    "$(realpath -e -- "$ffmpeg_archive")" "$ffmpeg_dir" | tee "$scratch/ffmpeg-build.log"
install -m644 "$ffmpeg_dir/ffmpeg-build.json" "$staged/etc/umi-build/ffmpeg-build.json"
timed_stage ffmpeg_runtime bash "$scripts/verify-ffmpeg-runtime.sh" "$staged" | tee -a "$scratch/ffmpeg-build.log"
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
if [[ -d $scratch/qcom-va ]]; then
    install -m644 -- "$scratch/qcom-va/build.json" "$result/qcom-va-build.json"
    install -m644 -- "$scratch/qcom-va-build.log" "$result/qcom-va-build.log"
fi
release=$(< "$kernel/include/config/kernel.release")
modules=$(realpath -m -- "$staged/lib/modules/$release")
[[ $modules == "$staged/"* && ! -e $modules && ! -L $modules ]]
mkdir -p -- "$modules"
rsync -a --chown=0:0 -- "$kernel/lib/modules/$release/" "$modules/"
if [[ -f $modules/extra/openzfs/zfs.ko ]]; then
    printf 'zfs\n' > "$staged/etc/modules-load.d/90-umi-openzfs.conf"
fi
boot_command=(env UMI_NATIVE_BTRFS=1 bash "$scripts/build-boot-pair.sh" "$boot" "$staged" "$uuid" "$scratch/boot-work" "$scratch/kernel")
if [[ ${UMI_PARALLEL_ASSEMBLY:-1} == 1 ]]; then
    # Boot reads the staged ZAP firmware; rootfs assembly reads the completed tree.
    timed_stage boot "${boot_command[@]}" &
    boot_pid=$!
else
    timed_stage boot "${boot_command[@]}"
fi
timed_stage rootfs env UMI_NATIVE_BTRFS=1 bash "$scripts/assemble-rootfs.sh" "$staged" btrfs "$uuid" "$result/rootfs.img"
if [[ -n $boot_pid ]]; then
    wait "$boot_pid"
    boot_pid=
fi
mv -- "$scratch/boot-work/boot/"boot-umi-*.img "$result/boot.img"
timed_stage release_verify env UMI_NATIVE_BTRFS=1 bash "$scripts/verify-release.sh" "$result/boot.img" "$result/rootfs.img" "$kernel"
timed_stage rootfs_verify "$FNOS_PYTHON" -B "$scripts/native-rootfs.py" verify "$result/rootfs.img" "$kernel" "$uuid" | tee "$result/rootfs-verify.log"
if [[ ${UMI_PARALLEL_ASSEMBLY:-1} == 1 ]]; then
    # Both operations only read the completed raw image.
    timed_stage raw_hash hash_rootfs &
    hash_pid=$!
fi
timed_stage sparse env UMI_SPARSE_SKIP_HASH=1 bash "$scripts/make-sparse-image.sh" "$result/rootfs.img" "$result/rootfs.simg"
if [[ -n $hash_pid ]]; then
    wait "$hash_pid"
    hash_pid=
else
    timed_stage raw_hash hash_rootfs
fi
if (( lineage )); then
    cp -- "$scratch/dtbo.img" "$result/"
else
    cp -- "$dtbo" "$result/dtbo.img"
    cp -- "$staged/etc/umi-build/stock-dtbo.txt" "$result/"
fi
if (( ! debug )); then
    cp -- "$kernel/$package_record" "$result/$provenance"
fi
install -m644 "$repo/docs/xiaomi-umi/flash-acceptance.md" "$result/FLASH.md"
install -m644 "$repo/tools/verify/collect-boot-evidence.sh" "$result/collect-boot-evidence.sh"
install -m644 "$repo/tools/verify/check-umi-usb.py" "$result/check-umi-usb.py"
cp -- "$staged/etc/umi-build/"*.json "$result/"
checksum_files=(boot.img rootfs.img rootfs.simg FLASH.md collect-boot-evidence.sh check-umi-usb.py build-timings.tsv
    "$provenance" firmware.json rootfs-policy.json rootfs-verify.log)
if [[ -d $scratch/qcom-va ]]; then checksum_files+=(qcom-va-build.json qcom-va-build.log); fi
cp -- "$scratch/ffmpeg-build.log" "$result/"
cp -- "$ffmpeg_dir/ffmpeg-build.json" "$result/"
checksum_files+=(ffmpeg-build.log ffmpeg-build.json)
if (( lineage )); then checksum_files+=(dtbo.img lineage-dtbo.json); else checksum_files+=(dtbo.img stock-dtbo.txt); fi
# Keep the published manifest order stable and include the finalized timings.
checksum_start=$SECONDS
(cd "$result"; sha256sum boot.img; cat "$scratch/rootfs.sha256"; sha256sum "${checksum_files[@]:2}") > "$result/SHA256SUMS"
printf 'Final checksum manifest: %ss\n' "$((SECONDS - checksum_start))"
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
