#!/usr/bin/env bash
# Internal entry point; build-kernel.sh prepares and verifies a fresh tree.
set -euo pipefail
if (($# < 1 || $# > 2)); then
    echo "Usage: $0 NEW_LINUX_WORK_DIR [FNOS_KERNEL_DIR]" >&2
    exit 2
fi
work=$(realpath -e -- "$1")
here=$(cd -- "$(dirname -- "$0")" && pwd)
platform=$(cd -- "$here/../../../../../platforms/qualcomm/sm8250" && pwd)
fnos_kernel=${2:-}
if [[ -n $fnos_kernel ]]; then
    fnos_kernel=$(realpath -e -- "$fnos_kernel")
fi
cd "$work"
rate=90
export CSOT_LAB="${CSOT_LAB:-0}"
rx_profile=${CSOT_RX_PROFILE:-off}
export CSOT_RX_PROFILE="$rx_profile"
touch_profile=${CSOT_TOUCH:-off}
export CSOT_TOUCH="$touch_profile"
case $touch_profile in
    off) ;;
    st-fts) [[ $CSOT_LAB == 0 && $rate == 90 ]] || { echo 'ST FTS requires the native 90 Hz profile' >&2; exit 2; } ;;
    *) echo 'CSOT_TOUCH must be off or st-fts' >&2; exit 2 ;;
esac
audio_profile=${CSOT_AUDIO:-0}
export CSOT_AUDIO="$audio_profile"
case $audio_profile in
    0) ;;
    1) [[ $CSOT_LAB == 0 && $rate == 90 ]] || { echo 'Umi audio requires the native 90 Hz profile' >&2; exit 2; } ;;
    *) echo 'CSOT_AUDIO must be 0 or 1' >&2; exit 2 ;;
esac
modem_profile=${CSOT_MODEM:-0}
export CSOT_MODEM="$modem_profile"
case $modem_profile in
    0) ;;
    1) [[ $CSOT_LAB == 0 && $rate == 90 ]] || { echo 'Umi LTE requires the native 90 Hz profile' >&2; exit 2; } ;;
    *) echo 'CSOT_MODEM must be 0 or 1' >&2; exit 2 ;;
esac
source "$here/display-revisions.sh"
case $CSOT_LAB in
    0)
        [[ -f $fnos_kernel/apply-compat.sh && -f $fnos_kernel/release-nas.config && -n $fnos_kernel ]] || {
            echo 'Native CSOT builds require the selected fnOS kernel inputs.' >&2; exit 2;
        }
        [[ $rx_profile == off ]] || { echo 'Wireless RX profiles require CSOT_LAB=1' >&2; exit 2; }
        out=kernel-out; localversion=-csot${rate}-sm8250 ;;
    1)
        [[ -z $fnos_kernel ]] || { echo 'CSOT lab builds do not take fnOS kernel inputs.' >&2; exit 2; }
        out=csot-out; localversion=-csot-lab
        case $rx_profile in
            off) ;;
            observe|link|epp|buck) fragments_rx="$here/wireless-rx-$rx_profile.config" ;;
            *) echo 'CSOT_RX_PROFILE must be off, observe, link, epp or buck' >&2; exit 2 ;;
        esac ;;
    *) echo 'CSOT_LAB must be 0 or 1' >&2; exit 2 ;;
esac
read -r linux_version linux_rev < kernel-source.tsv
test "$(git -C linux rev-parse HEAD)" = "$linux_rev"
command -v cc >/dev/null || { echo 'Host C compiler required for the panel harness' >&2; exit 1; }
mkdir "$out" display-inputs
# Keep the upstream snapshots intact. Stage the native port and its host harness only.
display_files=(
    kernel/{umi-l2.config,umi-csot.dts,umi-csot-dtbo-targets.txt}
    kernel/display/{Kconfig,umi-native-dsi.config,umi-native-dsi.dtsi,umi_abl_ubwc.h,umi_csot_commands.h,panel-xiaomi-umi-csot.c}
    kernel/display/bindings/xiaomi,umi-csot.yaml
    tools/{apply_display_port,apply_clock_handoff,apply_msm_fbdev,apply_power_port,source_layout,pack_android_boot_v2}.py
    tests/{test_native_display.py,native_panel_harness.c}
)
display_files+=(kernel/display/umi_csot_rate_90.h tools/isolate_abl_targets.py)
(cd "$display_source"; cp --parents -- "${display_files[@]}" "$work/display-inputs/")
fragments=("$out/native-display.config" "$here/btrfs-built-in.config" "$here/pci-wlan-power.config" display-inputs/kernel/display/umi-native-dsi.config)
mkdir board-lab-inputs
cp -a "$lab_source/kernel" "$lab_source/tools" "$lab_source/tests" board-lab-inputs/
fragments+=("$here/10-pd.config")
if [[ $out == csot-out ]]; then
    fragments+=("$here"/{20-pps,30-watchdog,40-nfc}.config)
    if [[ $rx_profile != off ]]; then fragments+=("$fragments_rx"); fi
else
    fragments+=("$here/release-hardware.config" "$fnos_kernel/release-nas.config")
    if [[ $touch_profile == st-fts ]]; then fragments+=("$here/touch-st-fts.config"); fi
    if [[ $audio_profile == 1 ]]; then fragments+=("$here/audio.config"); fi
    if [[ $modem_profile == 1 ]]; then fragments+=("$here/modem.config"); fi
fi
(cd display-inputs; python3 -B -m unittest tests.test_native_display.NativePanelTests.test_commands_fail_closed_reset_and_zero_brightness)
printf '%s\n' "$linux_rev" > linux/.display-source-revision
export ARCH=arm64 CROSS_COMPILE=${CROSS_COMPILE:-aarch64-linux-gnu-}
python3 "$here/stage.py" "$work"
if [[ $out == kernel-out ]]; then
    bash "$fnos_kernel/apply-compat.sh" "$work" "$platform"
fi
# Snapshot the final staged kernel files before Kbuild writes generated files.
(
    cd linux
    git diff --no-ext-diff --no-renames --name-only --diff-filter=d -z HEAD
    git ls-files --others --exclude-standard -z
) | LC_ALL=C sort -zu | (cd linux; xargs -0 -r sha256sum --) > "$out/staged-source.sha256"
# Record removals separately since they have no hash in the staged tree.
git -C linux diff --no-ext-diff --no-renames --name-only --diff-filter=D HEAD \
    | LC_ALL=C sort | sed 's/^/# removed: /' >> "$out/staged-source.sha256"
{
    sha256sum -- main-boot/dtb main-boot/kernel.config
    for input in "$here/csot-panel-brightness.patch" "${fragments[@]}"; do
        digest=$(sha256sum < "$input")
        name=$input
        case "$input" in
            "$here/"*) name=csot/${input##*/} ;;
            "$fnos_kernel/"*) name=fnos/${input##*/} ;;
        esac
        printf '%s  %s\n' "${digest%% *}" "$name"
    done
} > "$out/kernel-inputs.sha256"
linux/scripts/kconfig/merge_config.sh -m -O "$out" main-boot/kernel.config "${fragments[@]}"
make -C linux O="$work/$out" olddefconfig
for frag in "${fragments[@]}"; do
    while IFS= read -r line; do
        case $line in
            CONFIG_ENABLE_DEFAULT_TRACERS=y)
                # The minimal display config uses this fallback. The distribution's
                # generic tracer already provides the same event-tracing UAPI.
                grep -Fxq CONFIG_EVENT_TRACING=y "$out/.config" || exit 1 ;;
            CONFIG_*=*) grep -Fxq "$line" "$out/.config" || { echo "Missing $line" >&2; exit 1; } ;;
            '# CONFIG_'*' is not set') sym=${line#\# }; sym=${sym%% *}; ! grep -q "^${sym}=" "$out/.config" || exit 1 ;;
        esac
    done < "$frag"
done
for symbol in DRM_MSM_KMS_FBDEV FRAMEBUFFER_CONSOLE_DETECT_PRIMARY; do
    grep -Fxq "CONFIG_$symbol=y" "$out/.config"
done
if [[ $out == kernel-out ]]; then
    linux/scripts/diffconfig main-boot/kernel.config "$out/.config" > kernel-config.diff
    if grep -Eq '^CONFIG_(CHARGER_MISEED_UMI_PPS|CHARGER_BQ25970_CORE|CHARGER_UMI_RX1619|UMI_RX_.*)=[ym]$' "$out/.config"; then
        echo 'Unexpected experimental charging driver' >&2; exit 1
    fi
    for symbol in DRM_MSM VIDEO_QCOM_VENUS ATH11K_PCI BATTERY_MISEED_QCOM_FG CHARGER_MISEED_PM8150B \
        USB_CONFIGFS_NCM USB_CONFIGFS_ACM USB_ROLE_SWITCH USB_DWC3_DUAL_ROLE SCSI_UFS_QCOM EXT4_FS \
        SECURITY_APPARMOR OVERLAY_FS BRIDGE NETFILTER BTRFS_FS BTRFS_FS_POSIX_ACL; do
        grep -Eq "^CONFIG_${symbol}=[ym]$" "$out/.config" || { echo "Missing CONFIG_$symbol" >&2; exit 1; }
    done
fi
for symbol in BTRFS_FS CRYPTO_XXHASH CRYPTO_BLAKE2B RAID6_PQ XOR_BLOCKS BLK_DEV_LOOP; do
    grep -Fxq "CONFIG_${symbol}=y" "$out/.config" || {
        echo "Btrfs must be built into the kernel; CONFIG_${symbol} is not y" >&2
        exit 1
    }
done
dtb=$out/arch/arm64/boot/dts/qcom/sm8250-xiaomi-umi-csot.dtb
make -C linux O="$work/$out" LOCALVERSION="$localversion" -j"${JOBS:-$(nproc)}" qcom/sm8250-xiaomi-umi-csot.dtb
python3 "$here/verify-dtb.py" "$dtb" "$rate" "$CSOT_LAB" "$rx_profile" "$touch_profile" "$audio_profile" "$modem_profile"
python3 "$here/abl-display.py" "$dtb" "$out/boot-csot.dtb" display-inputs/kernel/umi-csot-dtbo-targets.txt main-boot/dtb
make -C linux O="$work/$out" LOCALVERSION="$localversion" -j"${JOBS:-$(nproc)}" Image modules
test "$(< "$out/include/config/kernel.release")" = "${linux_version}${localversion}"
if find "$out" -type f -name 'btrfs.ko*' -print -quit | grep -q .; then
    echo 'Btrfs was built as a module; expected built-in CONFIG_BTRFS_FS=y' >&2
    exit 1
fi
(cd "$out"; sha256sum arch/arm64/boot/Image boot-csot.dtb native-display-cmdline > SHA256SUMS)
printf '%s\n' "$rate" > "$out/refresh"
printf '%s\n' "$touch_profile" > "$out/touch-profile"
printf '%s\n' "$audio_profile" > "$out/audio-profile"
printf '%s\n' "$modem_profile" > "$out/modem-profile"
cp -- kernel-source.tsv armbian-patches.tsv "$out/"
printf '%s\n' "$display_source_rev" > "$out/display-source.sha"
printf '%s\n' "$lab_source_rev" > "$out/lab-source.sha"
if [[ $out == csot-out ]]; then
    printf '%s\n' "$rx_profile" > "$out/wireless-rx-profile"
    if [[ $rx_profile != off ]]; then
        sha256sum linux/drivers/power/supply/umi-wired/rx1619{.c,-mailbox.h} > "$out/wireless-rx-source.sha256"
        find board-lab-inputs/kernel/power -type f -print | LC_ALL=C sort | xargs sha256sum \
            >> "$out/wireless-rx-source.sha256"
    fi
fi
