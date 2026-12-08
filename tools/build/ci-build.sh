#!/usr/bin/env bash
# Build a Umi kernel package on a disposable Ubuntu runner.
set -euo pipefail
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$repo"
if [[ ${1:-} == --help || ${1:-} == -h ]]; then
    echo "Usage: $0 PROFILE NEW_NATIVE_WORK_DIR"
    exit 0
fi
profile=${1:?specify a Umi kernel profile}
case $profile in release|csot-60|csot-90|csot-90-touch|csot-90-audio|csot-90-touch-audio|csot-90-touch-audio-lte|lab-60|lab-90) ;; *) exit 2 ;; esac
[[ $# == 2 ]] || { echo "Usage: $0 PROFILE NEW_NATIVE_WORK_DIR" >&2; exit 2; }
work=$(realpath -m -- "$2")
case $work in /mnt/*) echo 'Use a native Linux filesystem for kernel builds.' >&2; exit 2 ;; esac
package=false
if [[ $profile != lab-* && ${PACKAGE_UMI_KERNEL:-false} == true ]]; then
    package=true
fi
if [[ -n ${UMI_LINUX_PIN:-} ]]; then
    : "${UMI_BASE_INPUT_DIR:?UMI_LINUX_PIN requires a local UMI_BASE_INPUT_DIR}"
    : "${KERNEL_BUNDLE:?UMI_LINUX_PIN requires a local KERNEL_BUNDLE}"
fi
mkdir -- "$work"
mkdir "$work/evidence"
exec > >(tee "$work/evidence/build.log") 2>&1
source platforms/qualcomm/sm8250/kernel/source.sh
release=${umi_boot_donor_url%/*}
boot=${umi_boot_donor_url##*/}
if [[ -n ${UMI_BASE_INPUT_DIR:-} ]]; then
    base_inputs=$(realpath -e -- "$UMI_BASE_INPUT_DIR")
    [[ -d $base_inputs ]] || { echo "Not a directory: $base_inputs" >&2; exit 1; }
    fetch() {
        [[ -f $base_inputs/$1 ]] || { echo "Missing cached base input: $base_inputs/$1" >&2; exit 1; }
        cp -- "$base_inputs/$1" "$work/$1"
    }
else
    fetch() { curl --fail --location --retry 4 --retry-all-errors -o "$work/$1" "$release/$1"; }
fi
git rev-parse HEAD > "$work/evidence/project.sha"
printf '%s\n' "$profile" > "$work/evidence/profile"
compiler=${CROSS_COMPILE:-aarch64-linux-gnu-}gcc
python3 -B tools/build/project_checkout.py "$repo" "$work" > "$work/evidence/project-status.txt"
check_project() {
    local head status
    head=$(git rev-parse HEAD) || return
    status=$(python3 -B tools/build/project_checkout.py "$repo" "$work") || return
    if [[ $head != "$(< "$work/evidence/project.sha")" ||
          -s $work/evidence/project-status.txt || -n $status ]]; then
        echo 'Kernel packages and lab builds require the same clean project checkout throughout.' >&2
        return 1
    fi
}
if [[ $profile == lab-* || $package == true ]]; then
    check_project
fi
{
    "$compiler" --version
    "${CROSS_COMPILE:-aarch64-linux-gnu-}ld" --version
    make --version
    dtc --version
    pahole --version
    printf 'JOBS=%s\n' "${JOBS:-$(nproc)}"
    printf 'KBUILD_BUILD_TIMESTAMP=%s\nKBUILD_BUILD_USER=%s\nKBUILD_BUILD_HOST=%s\nKBUILD_BUILD_VERSION=%s\n' \
        "${KBUILD_BUILD_TIMESTAMP:-}" "${KBUILD_BUILD_USER:-}" "${KBUILD_BUILD_HOST:-}" "${KBUILD_BUILD_VERSION:-}"
} | tee "$work/evidence/kernel-toolchain.txt"
if [[ ${GITHUB_ACTIONS:-} == true ]]; then
    printf '%s\t%s\t%s\t%s\n' "$GITHUB_REPOSITORY" "$GITHUB_REF_NAME" "$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT" > "$work/evidence/actions.tsv"
fi
unset CSOT_REFRESH CSOT_LAB CSOT_TOUCH CSOT_AUDIO CSOT_MODEM
if [[ $profile != lab-* ]]; then
    unset CSOT_RX_PROFILE
fi
case $profile in
    release) export CSOT_REFRESH=60 ;;
    csot-90-touch) export CSOT_REFRESH=90 CSOT_TOUCH=st-fts ;;
    csot-90-audio) export CSOT_REFRESH=90 CSOT_AUDIO=1 ;;
    csot-90-touch-audio) export CSOT_REFRESH=90 CSOT_TOUCH=st-fts CSOT_AUDIO=1 ;;
    csot-90-touch-audio-lte) export CSOT_REFRESH=90 CSOT_TOUCH=st-fts CSOT_AUDIO=1 CSOT_MODEM=1 ;;
    *) export CSOT_REFRESH=${profile#*-} ;;
esac
fetch "$boot"
if [[ $package == true ]]; then
    lock=tools/source/archive_lock.py
    archive=$(python3 -B "$lock" openzfs archive)
    if [[ -z ${UMI_ZFS_ARCHIVE:-} ]]; then
        if [[ -n ${base_inputs:-} ]]; then
            fetch "$archive"
        else
            bash tools/source/fetch.sh openzfs "$work/$archive"
        fi
        UMI_ZFS_ARCHIVE=$work/$archive
    fi
    UMI_ZFS_ARCHIVE=$(realpath -e -- "$UMI_ZFS_ARCHIVE")
    export UMI_ZFS_ARCHIVE
    python3 -B "$lock" openzfs --archive "$UMI_ZFS_ARCHIVE"
fi
if [[ $profile == lab-* ]]; then
    export CSOT_LAB=1
fi
# The project builders verify source revisions and baseline SHA-256 before use.
UMI_PATCH_MANIFEST="$work/evidence/armbian-patches.tsv" bash tools/build/kernel.sh "$work/$boot" "$work/kernel"
kernel_out=$work/kernel/kernel-out
if [[ $profile == lab-* ]]; then
    kernel_out=$work/kernel/csot-out
    install -m644 "$kernel_out/wireless-rx-profile" "$work/evidence/wireless-rx-profile"
    if [[ -f $kernel_out/wireless-rx-source.sha256 ]]; then
        install -m644 "$kernel_out/wireless-rx-source.sha256" "$work/evidence/wireless-rx-source.sha256"
    fi
fi
install -m644 "$kernel_out/touch-profile" "$work/evidence/touch-profile"
install -m644 "$kernel_out/audio-profile" "$work/evidence/audio-profile"
install -m644 "$kernel_out/modem-profile" "$work/evidence/modem-profile"
for file in kernel-source.tsv display-source.sha staged-source.sha256 kernel-inputs.sha256; do
    install -m644 "$kernel_out/$file" "$work/evidence/$file"
done
if [[ $profile == lab-* ]]; then
    install -m644 "$kernel_out/lab-source.sha" "$work/evidence/lab-source.sha"
fi
if [[ -f $work/kernel/trim-patches.tsv ]]; then
    install -m644 "$work/kernel/trim-patches.tsv" "$work/evidence/trim-patches.tsv"
fi
output=$work/evidence/kernel
for file in arch/arm64/boot/Image boot-csot.dtb native-display-cmdline \
    include/config/kernel.release .config SHA256SUMS; do
    install -Dm644 "$kernel_out/$file" "$output/$file"
done
(cd "$output"; sha256sum -c SHA256SUMS)
if [[ $package == true ]]; then
    module_root=$work/kernel-modules
    krel=$(< "$kernel_out/include/config/kernel.release")
    make -s -C "$work/kernel/linux" O="$kernel_out" ARCH=arm64 \
        CROSS_COMPILE="${CROSS_COMPILE:-aarch64-linux-gnu-}" LOCALVERSION="-csot${CSOT_REFRESH}-sm8250" \
        -j"${JOBS:-$(nproc)}" INSTALL_MOD_PATH="$module_root" INSTALL_MOD_STRIP=1 modules_install
    rm -f "$module_root/lib/modules/$krel/build" "$module_root/lib/modules/$krel/source"
    depmod -b "$module_root" "$krel"
    bash tools/build/build-openzfs.sh "$work/kernel/linux" "$kernel_out" "$module_root" "$work/openzfs"
    (cd "$work/openzfs"; sha256sum -- "$archive") > "$work/evidence/openzfs-source.sha256"
    check_project
    python3 -B tools/build/kernel-release.py pack "$kernel_out" "$module_root" "$work/evidence" \
        --profile "$profile" --source "$(< "$work/evidence/project.sha")"
fi
(
    cd "$work/evidence"
    # build.log is still streaming. It is retained alongside the manifest.
    {
        find . -maxdepth 1 -type f ! -name build.log ! -name SHA256SUMS -print0
        printf '%s\0' kernel/{.config,include/config/kernel.release,SHA256SUMS}
    } | LC_ALL=C sort -z | xargs -0 sha256sum > SHA256SUMS
    sha256sum -c SHA256SUMS
)
if [[ $profile == lab-* ]]; then
    python3 -B tools/build/charging-lab-evidence.py verify "$repo" "$work"
fi
