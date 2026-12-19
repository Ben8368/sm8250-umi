#!/usr/bin/env bash
# Build Linux Stable with the configuration embedded in the Umi boot donor.
set -euo pipefail

repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
source "$repo/platforms/qualcomm/sm8250/kernel/source.sh"
if [[ ${1:-} == --help || ${1:-} == -h ]]; then
    echo "Usage: $0 MAIN_BOOT_IMG NEW_LINUX_WORK_DIR"
    exit 0
fi
if (($# != 2)); then
    echo "Usage: $0 MAIN_BOOT_IMG NEW_LINUX_WORK_DIR" >&2
    exit 2
fi
boot=$(realpath -e -- "$1")
work=$(realpath -m -- "$2")
case "$work" in /mnt/*) echo 'Use a native Linux filesystem for kernel builds.' >&2; exit 2 ;; esac
printf '%s  %s\n' "$umi_boot_donor_sha256" "$boot" | sha256sum -c -
pin=${UMI_LINUX_PIN:-}
if [[ -n $pin ]]; then
    bundle=$(realpath -e -- "${KERNEL_BUNDLE:?UMI_LINUX_PIN requires a local KERNEL_BUNDLE}")
    export GIT_ALLOW_PROTOCOL=file GIT_NO_LAZY_FETCH=1
elif [[ -n ${KERNEL_BUNDLE:-} ]]; then
    bundle=$(realpath -e -- "$KERNEL_BUNDLE")
fi
default_version=auto-6.18
if [[ ${CSOT_LAB:-0} != 0 || -n $pin ]]; then
    default_version=auto
fi
linux_source=$(resolve_umi_linux "${UMI_KERNEL_VERSION:-$default_version}" "$pin")
read -r linux_version linux_commit <<< "$linux_source"
if [[ $linux_version == 7.3.* && ${CSOT_LAB:-0} == 0 ]]; then
    echo 'Linux 7.3.y currently requires CSOT_LAB=1; fnOS compatibility has not been ported. Use UMI_KERNEL_VERSION=auto-6.18 for native builds.' >&2
    exit 2
fi
mkdir -- "$work"
cd -- "$work"

if [[ -n ${bundle:-} ]]; then
    printf 'Building Linux v%s (%s) from local Git input.\n' "$linux_version" "$linux_commit"
    git clone --no-checkout -- "$bundle" linux
    if [[ -n $pin && $(git -C linux rev-parse --verify "refs/tags/v$linux_version^{commit}") != "$linux_commit" ]]; then
        echo "Local Linux tag v$linux_version does not match the pinned commit." >&2
        exit 1
    fi
    git -C linux checkout --detach "$linux_commit"
else
    printf 'Building Linux v%s (%s), resolved from %s\n' "$linux_version" "$linux_commit" "$umi_linux_repo"
    git clone --depth 1 --branch "v$linux_version" -- "$umi_linux_repo" linux
fi
test "$(git -C linux rev-parse HEAD)" = "$linux_commit"
test "$(make -s -C linux kernelversion)" = "$linux_version"
printf '%s\n' "$linux_source" > kernel-source.tsv
unpack_bootimg --boot_img "$boot" --out main-boot
gzip -dc main-boot/kernel > main-boot/Image
linux/scripts/extract-ikconfig main-boot/Image > main-boot/kernel.config
locked_config=$repo/devices/xiaomi/umi/kernel/config/umi-6.18.60-base.config
cmp -- main-boot/kernel.config "$locked_config" || {
    echo 'Base kernel config differs from the checked-in, SHA-locked release config.' >&2
    exit 1
}
armbian_patches=$repo/platforms/qualcomm/sm8250/sources/armbian-34f4924/patch/kernel/archive/sm8250-6.18
test -d "$armbian_patches"
patch_manifest=${UMI_PATCH_MANIFEST:-$work/armbian-patches.tsv}
port="$repo/platforms/qualcomm/sm8250/kernel"
patch_series="$port/patches/sm8250-${linux_version%.*}"
apply_umi_armbian_patches "$work/linux" "$linux_commit" "$armbian_patches" "$patch_manifest" \
    "$patch_series/armbian.series"
if [[ $linux_version == 7.3.* ]]; then
    bash "$port/apply-7.3.sh" "$work/linux" "$patch_manifest"
fi
patch_path="$port/patches/sm8250-6.18/0070-soc-qcom-match-abl-kona-compatible.patch"
patch_sha=$(sha256sum < "$patch_path")
patch_sha=${patch_sha%% *}
if git -C linux apply --reverse --check --exclude=drivers/soc/qcom/ubwc_config.c "$patch_path" 2>/dev/null; then
    status=already-present
elif git -C linux apply --exclude=drivers/soc/qcom/ubwc_config.c "$patch_path"; then
    status=applied
else
    printf '%s\t%s\tconflict\tFailed mandatory Umi cpufreq/PD mapper changes\n' "${patch_path##*/}" "$patch_sha" >> "$patch_manifest"
    exit 1
fi
printf '%s\t%s\t%s\tCPUfreq and PD mapper hunks\n' "${patch_path##*/}" "$patch_sha" "$status" >> "$patch_manifest"
printf '%s:ubwc_config.c\t%s\treviewed-skip\tNative DSI port handles UBWC; preserve upstream table\n' \
    "${patch_path##*/}" "$patch_sha" >> "$patch_manifest"
for name in 0071-usb-typec-qcom-complete-pdphy-signal-tx.patch \
        0072-scsi-ufs-distinguish-undefined-clock-wait.patch \
        0073-pci-pwrctrl-expose-pwrseq-config.patch \
        0077-scsi-ufs-qcom-fix-sequential-read-variance.patch \
        0079-scsi-ufs-qcom-enable-auto-hibern8-clock-request.patch \
        0080-sched-fair-skip-misfit-load-when-dst-cannot-help.patch \
        0081-sched-fair-skip-active-balance-for-dequeued-task.patch; do
    if [[ $linux_version == 7.3.* && ( $name == 0079-* || $name == 0081-* ) ]]; then
        # The 7.3 platform step verifies the upstream implementation.
        continue
    fi
    patch_path="$port/patches/sm8250-6.18/$name"
    patch_sha=$(sha256sum < "$patch_path")
    patch_sha=${patch_sha%% *}
    reason='Required Umi runtime patch'
    expected_sha=
    case "$name" in
        0073-*) reason='Allow built-in PCI power sequencing for QCA6390 WLAN' ;;
        0077-*)
            reason='Upstream b2ededcb271b37510366cbf6853be193d681ba5c widens UFS devfreq hysteresis'
            expected_sha=14a11668eea9f68f1fa6f83368ee4dc6dd97ce6350c9044898bbc5353ddd3e31 ;;
        0079-*)
            reason='Upstream 76417038c4d61fc3d407625c0b9332942f13e142 enables clock requests on AH8-capable hosts'
            expected_sha=1149aeda04060afa92929d1d7ce3c029e7a645905b5b4785b9cca6cc28928ffe ;;
        0080-*)
            reason='Upstream 0fbd428d078876cefe908efdbee47a4d5adc5f24 gates misfit accounting by destination capacity'
            expected_sha=a984bcc63de400b8020caee41d26b10326bf035873dc25309d7d9b6c157ba207 ;;
        0081-*)
            reason='Upstream cdd9e37ed46ac1a80c1c9d4ec430096a0f1c419c skips active balance when the source task is dequeued'
            expected_sha=8b13e7e1b993b149d7708f46ece335be3401ebb2b78f8c68ee2a8321941b7bb2 ;;
    esac
    if [[ -n $expected_sha && $patch_sha != "$expected_sha" ]]; then
        printf '%s\t%s\tconflict\tUpstream patch digest mismatch\n' "$name" "$patch_sha" >> "$patch_manifest"
        exit 1
    fi
    if git -C linux apply --reverse --check -- "$patch_path" 2>/dev/null; then
        status=already-present
    elif git -C linux apply -- "$patch_path"; then
        status=applied
    else
        printf '%s\t%s\tconflict\t%s\n' "$name" "$patch_sha" "$reason" >> "$patch_manifest"
        exit 1
    fi
    printf '%s\t%s\t%s\t%s\n' "$name" "$patch_sha" "$status" "$reason" >> "$patch_manifest"
done
if [[ $patch_manifest != "$work/armbian-patches.tsv" ]]; then
    cp -- "$patch_manifest" "$work/armbian-patches.tsv"
fi
board="$repo/devices/xiaomi/umi/kernel"
cp "$board"/dts/* linux/arch/arm64/boot/dts/qcom/
cat >> linux/arch/arm64/boot/dts/qcom/Makefile <<'MAKEFILE'

dtb-$(CONFIG_ARCH_QCOM) += sm8250-xiaomi-umi-csot.dtb
MAKEFILE
# Release and lab builds use the checked-in native display source snapshots.
if [[ ${CSOT_LAB:-0} == 0 ]]; then
    exec bash "$board/scripts/build.sh" "$work" "$repo/distributions/fnos/kernel"
fi
exec bash "$board/scripts/build.sh" "$work"
