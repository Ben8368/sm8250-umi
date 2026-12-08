#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Build the external modules against the same configured tree as the Umi Image.
set -euo pipefail
linux=$(realpath -e -- "${1:?Linux source}")
obj=$(realpath -e -- "${2:?kernel build}")
module_root=$(realpath -e -- "${3:?staged modules root}")
work=$(realpath -m -- "${4:?new work directory}")
source_archive=$(realpath -e -- "${UMI_ZFS_ARCHIVE:?set to the staged OpenZFS source archive}")
lock=$(dirname -- "${BASH_SOURCE[0]}")/../source/archive_lock.py
metadata=$(python3 -B "$lock" openzfs version archive)
IFS=$'\t' read -r version archive <<< "$metadata"
lock=$(realpath -e -- "$lock")
mkdir -- "$work"
cd "$work"
release=$(< "$obj/include/config/kernel.release")
[[ $release =~ ^6\.18\.[0-9]+(-csot(60|90)-sm8250)$ ]]
export LOCALVERSION=${BASH_REMATCH[1]} ARCH=arm64 CROSS_COMPILE=${CROSS_COMPILE:-aarch64-linux-gnu-}
# Keep the locked source compatible with the native ARM64 donor's ZFS userspace.
cp -- "$source_archive" "$archive"
python3 -B "$lock" openzfs --archive "$archive"
tar --no-same-owner -xzf "$archive"
cd "$version"
./configure --host="${CROSS_COMPILE%-}" --build="$(gcc -dumpmachine)" --with-config=kernel --with-linux="$linux" --with-linux-obj="$obj"
make -j"${JOBS:-$(nproc)}"
target="$module_root/lib/modules/$release/extra/openzfs"
mkdir -p -- "$target"
for name in spl zfs; do
    file="module/$name.ko"
    magic=$(modinfo -F vermagic "$file")
    [[ ${magic%% *} == "$release" && $(modinfo -F name "$file") == "$name" ]]
    "${CROSS_COMPILE}strip" --strip-debug -o "$target/$name.ko" "$file"
    sha256sum "$target/$name.ko"
done
# Keep corresponding upstream source and license notices with the modules.
install -m644 ../"$archive" "$target/"
install -m644 LICENSE COPYRIGHT NOTICE AUTHORS "$target/"
depmod -b "$module_root" "$release"
modprobe -d "$module_root" -S "$release" --show-depends zfs
