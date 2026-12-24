#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail

if [[ ${1:-} == --help || ${1:-} == -h ]]; then
  echo "usage: $0 PINNED_UEFI_SOURCE_DIR [NEW_OUTPUT_DIR]"
  echo 'Set UMI_EFI_KERNEL_EVIDENCE and UMI_EFI_BUSYBOX_DEB together for a generic CSOT kernel.'
  echo 'Set UMI_EFI_RUNTIME_RESET=1 for the EFI runtime reset candidate.'
  echo 'Set UMI_EFI_RUNTIME_WARM=1 with UMI_EFI_RUNTIME_RESET=1 for a warm reset probe.'
  echo 'Set UMI_EFI_RUNTIME_SHUTDOWN=1 with UMI_EFI_RUNTIME_RESET=1 for a shutdown probe.'
  echo 'For native fnOS set UMI_EFI_FNOS_BOOT, UMI_EFI_FNOS_SHA256 and UMI_EFI_FNOS_ROOT_UUID.'
  echo 'Set UMI_EFI_UFS_HANDOFF_IDENTITY=1 to include the experimental UFS handoff adapter.'
  echo 'Set UMI_EFI_UFS_RESERVED_CONTEXT_BANK only for a platform-reserved exclusive context bank.'
  echo 'Set UMI_EFI_SMMU_SURVEY=1 for the read-only SMMU survey, without UFS handoff.'
  exit 0
fi
if [[ $# -lt 1 || $# -gt 2 ]]; then
  echo "usage: $0 PINNED_UEFI_SOURCE_DIR [NEW_OUTPUT_DIR]" >&2
  exit 2
fi
if [[ $(uname -s) != Linux || ( $(uname -m) != x86_64 && $(uname -m) != aarch64 ) ]]; then
  echo "The upstream UEFI builder recommends Linux x86_64/aarch64; refusing this unqualified host." >&2
  exit 1
fi

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source_dir=$(cd -- "$1" && pwd)
if [[ ${UMI_EFI_RUNTIME_WARM:-0} == 1 && ${UMI_EFI_RUNTIME_RESET:-0} != 1 ]]; then
  echo 'UMI_EFI_RUNTIME_WARM requires UMI_EFI_RUNTIME_RESET=1' >&2
  exit 2
fi
if [[ ${UMI_EFI_RUNTIME_SHUTDOWN:-0} == 1 &&
      ( ${UMI_EFI_RUNTIME_RESET:-0} != 1 || ${UMI_EFI_RUNTIME_WARM:-0} == 1 ) ]]; then
  echo 'UMI_EFI_RUNTIME_SHUTDOWN requires runtime reset and excludes warm reset' >&2
  exit 2
fi
profile_args=()
if [[ -n ${UMI_EFI_FNOS_BOOT:-} || -n ${UMI_EFI_FNOS_SHA256:-} || -n ${UMI_EFI_FNOS_ROOT_UUID:-} ]]; then
  if [[ -n ${UMI_EFI_KERNEL_EVIDENCE:-} || -n ${UMI_EFI_BUSYBOX_DEB:-} ]]; then
    echo 'fnOS and generic kernel inputs are mutually exclusive' >&2
    exit 2
  fi
  profile_args=(--fnos-boot "$(realpath -e -- "${UMI_EFI_FNOS_BOOT:?missing fnOS boot image}")"
    --fnos-boot-sha256 "${UMI_EFI_FNOS_SHA256:?missing fnOS boot digest}"
    --fnos-root-uuid "${UMI_EFI_FNOS_ROOT_UUID:?missing fnOS root UUID}")
  if [[ -n ${UMI_EFI_FNOS_ESP_UUID:-} ]]; then
    profile_args+=(--fnos-esp-uuid "$UMI_EFI_FNOS_ESP_UUID")
  fi
fi
if [[ -n ${UMI_EFI_FNOS_ESP_UUID:-} && -z ${UMI_EFI_FNOS_BOOT:-} ]]; then
  echo 'UMI_EFI_FNOS_ESP_UUID requires native fnOS inputs' >&2
  exit 2
fi
if [[ -n ${UMI_EFI_KERNEL_EVIDENCE:-} || -n ${UMI_EFI_BUSYBOX_DEB:-} ]]; then
  profile_args=(--kernel-evidence "$(realpath -e -- "${UMI_EFI_KERNEL_EVIDENCE:?missing generic kernel evidence}")"
                --busybox-deb "$(realpath -e -- "${UMI_EFI_BUSYBOX_DEB:?missing pinned BusyBox package}")")
fi
if [[ ${UMI_EFI_UFS_HANDOFF_IDENTITY:-0} == 1 ]]; then
  profile_args+=(--umi-ufs-handoff-identity)
fi
if [[ -n ${UMI_EFI_UFS_RESERVED_CONTEXT_BANK:-} ]]; then
  if [[ ${UMI_EFI_UFS_HANDOFF_IDENTITY:-0} != 1 ]]; then
    echo 'A reserved context bank requires UMI_EFI_UFS_HANDOFF_IDENTITY=1' >&2
    exit 2
  fi
  profile_args+=(--umi-ufs-reserved-context-bank "$UMI_EFI_UFS_RESERVED_CONTEXT_BANK")
fi
if [[ ${UMI_EFI_SMMU_SURVEY:-0} == 1 ]]; then
  if [[ ${UMI_EFI_UFS_HANDOFF_IDENTITY:-0} == 1 ]]; then
    echo 'SMMU survey and UFS handoff are mutually exclusive' >&2
    exit 2
  fi
  profile_args+=(--umi-smmu-survey)
fi
for tool in flock mkfs.fat fsck.fat mcopy; do
  if ! command -v "$tool" >/dev/null; then
    echo "missing $tool (install util-linux, dosfstools and mtools)" >&2
    exit 1
  fi
done
exec 9>"$source_dir/.git/sm8250-umi-uefi.lock"
flock -n 9 || { echo "another Umi UEFI build is using $source_dir" >&2; exit 1; }
if [[ $# -eq 2 ]]; then
  mkdir -- "$2"
  output_dir=$(cd -- "$2" && pwd)
else
  output_dir=$(mktemp -d "$source_dir/umiLinux-run.XXXXXX")
fi
printf 'Umi UEFI evidence directory: %s\n' "$output_dir"

cd "$source_dir"
{
  "$script_dir/verify-source.sh" "$source_dir"
  if ! git diff --quiet --ignore-submodules=all HEAD --; then
    echo "tracked UEFI checkout files differ from the pin; use a clean fetched clone" >&2
    exit 1
  fi
  printf 'SM8250-UMI HEAD: %s\n' "$(git -C "$script_dir" rev-parse HEAD)"
  printf 'Profile: umiLinux DEBUG CLANGPDB AARCH64\n'
  if [[ ${GITHUB_ACTIONS:-} == true ]]; then
    printf 'Actions run: %s, attempt: %s\n' "$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT"
  fi
  sha256sum "$script_dir"/{source-lock.json,prepare-linux-profile.py,package-ram-experiment.py,build-linux-ram-experiment.sh,verify-source.sh}
  if [[ -n ${UMI_EFI_KERNEL_EVIDENCE:-} ]]; then
    cat "${profile_args[1]}/kernel-source.tsv"
    sha256sum "${profile_args[1]}/SHA256SUMS" "${profile_args[3]}" \
      "$script_dir"/{linux-efi-payload.py,efi-probe.sh,efi-memory-probe.sh}
  fi
  if [[ -n ${UMI_EFI_FNOS_BOOT:-} ]]; then
    sha256sum "${profile_args[1]}" "$script_dir/fnos-efi-payload.py"
  fi
  if [[ ${UMI_EFI_RUNTIME_RESET:-0} == 1 ]]; then
    profile_args+=(--runtime-reset)
    sha256sum "$script_dir"/{prepare-runtime-reset.py,efi-runtime-probe.sh}
  fi
  if [[ ${UMI_EFI_RUNTIME_WARM:-0} == 1 ]]; then
    profile_args+=(--runtime-warm)
    sha256sum "$script_dir/efi-runtime-warm.sh"
  fi
  if [[ ${UMI_EFI_RUNTIME_SHUTDOWN:-0} == 1 ]]; then
    profile_args+=(--runtime-shutdown)
    sha256sum "$script_dir/efi-runtime-shutdown.sh"
  fi
  if [[ -n ${UMI_EFI_FNOS_ESP_UUID:-} && ${UMI_EFI_UFS_HANDOFF_IDENTITY:-0} == 1 ]]; then
    sha256sum "$script_dir/physical-esp-capability.py"
  fi
  sha256sum Resources/MuPatches/{AsmMacroLib,Auth-Service,Boot-Manager,Timer,Usb-Bus}.patch
  python3 -u "$script_dir/prepare-linux-profile.py" "$source_dir" "${profile_args[@]}"
  export CLANGPDB_AARCH64_PREFIX=${CLANGPDB_AARCH64_PREFIX:-aarch64-linux-gnu-}
  # Stuart imports DeviceBuild.py from the hashed overlay.
  export PYTHONDONTWRITEBYTECODE=1
  python3 -u build_uefi.py --device umiLinux --release DEBUG
} 2>&1 | tee "$output_dir/build.log"

fd=Build/umiLinuxPkg/DEBUG_CLANGPDB/FV/SILICIUM_UEFI.fd
cp BootShim/BootShim.bin "$fd" Resources/DTBs/umiLinux.dtb \
  Platforms/Xiaomi/umiLinuxPkg/overlay-manifest.json Build/BUILDLOG_umiLinuxPkg.txt "$output_dir/"
mkdir "$output_dir/AARCH64"
cp Build/umiLinuxPkg/DEBUG_CLANGPDB/AARCH64/{UmiLinuxBoot,VirtLinuxBoot}.efi "$output_dir/AARCH64/"
if [[ -n ${UMI_EFI_FNOS_ESP_UUID:-} ||
      ( ${UMI_EFI_UFS_HANDOFF_IDENTITY:-0} == 1 && -n ${UMI_EFI_FNOS_BOOT:-} ) ]]; then
  cp Build/umiLinuxPkg/DEBUG_CLANGPDB/AARCH64/UmiPhysicalEspBoot.efi "$output_dir/AARCH64/"
fi
capability_files=()
if [[ -n ${UMI_EFI_FNOS_ESP_UUID:-} && ${UMI_EFI_UFS_HANDOFF_IDENTITY:-0} == 1 ]]; then
  python3 "$script_dir/physical-esp-capability.py" "$output_dir"
  capability_files+=(physical-esp-capability.json)
fi
cmp Mu-umiLinux-0.bin <(cat BootShim/BootShim.bin "$fd")
{
  ramdisk="$output_dir/ram-fat.img"
  truncate -s 8M "$ramdisk"
  mkfs.fat --invariant -F 16 -s 1 -n UMIDIAG "$ramdisk"
  printf 'FnNAS Xiaomi Umi diagnostic RAM payload\n' > "$output_dir/README.TXT"
  TZ=UTC touch -t 202001010000 "$output_dir/README.TXT"
  TZ=UTC mcopy -m -i "$ramdisk" "$output_dir/README.TXT" ::README.TXT
  fsck.fat -n "$ramdisk"
  mcopy -i "$ramdisk" ::README.TXT - | cmp - "$output_dir/README.TXT"
  python3 "$script_dir/package-ram-experiment.py" "$output_dir" \
    --mkbootimg "$source_dir/Resources/Scripts/mkbootimg.py"
} 2>&1 | tee "$output_dir/audit.log"
(
  cd "$output_dir"
  sha256sum BootShim.bin SILICIUM_UEFI.fd umiLinux.dtb ram-fat.img README.TXT \
    overlay-manifest.json BUILDLOG_umiLinuxPkg.txt build.log audit.log Mu-umiLinux-*.img AARCH64/*.efi \
    "${capability_files[@]}" > SHA256SUMS
  sha256sum -c SHA256SUMS
)
