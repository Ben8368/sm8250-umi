#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run the standalone EFI applications with synthetic FDT, not handset firmware.
set -euo pipefail
if [[ $# != 3 ]]; then
    echo "Usage: $0 BUILT_EDK2_TREE QEMU_EFI_FD NEW_EVIDENCE_DIR" >&2
    exit 2
fi
tools=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source_dir=$(realpath -e -- "$1")
firmware=$(realpath -e -- "$2")
evidence=$(realpath -m -- "$3")
app_dir=$source_dir/Build/umiLinuxPkg/DEBUG_CLANGPDB/AARCH64
project_sha=$(git -C "$tools" rev-parse HEAD)
edk2_sha=$(git -C "$source_dir" rev-parse HEAD)
mkdir -- "$evidence"
cd -- "$evidence"
{
    printf 'Project commit: %s\n' "$project_sha"
    printf 'EDK2 source: %s\n' "$edk2_sha"
    printf 'Profile: umiLinux DEBUG CLANGPDB AARCH64 (QEMU virt EFI applications only)\n'
    if [[ ${GITHUB_ACTIONS:-} == true ]]; then
        printf 'Actions: %s run %s attempt %s\n' "$GITHUB_REPOSITORY" "$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT"
    fi
    qemu-system-aarch64 --version
    sha256sum -- "$app_dir/LinuxFdtDiag.efi" "$app_dir/UmiFdtRelay.efi" "$firmware"
    run=(python3 -B "$tools/test-fdt-diag-qemu.py")
    "${run[@]}" "$app_dir/LinuxFdtDiag.efi" "$firmware" fdt.log
    "${run[@]}" --relay "$app_dir/UmiFdtRelay.efi" "$firmware" relay.log
    "${run[@]}" --landscape "$app_dir/LinuxFdtDiag.efi" "$firmware" landscape
} 2>&1 | tee qemu-diagnostics.log
sha256sum qemu-diagnostics.log fdt.log relay.log landscape/serial.log landscape/*.ppm > SHA256SUMS
sha256sum -c SHA256SUMS
