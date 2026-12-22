#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run the packaged applications against the staged image's ARM64 userspace.
set -euo pipefail

root=$(realpath -e -- "${1:?Pass the staged native rootfs directory}")
[[ $root != / && -d $root ]]
tool_dir=/usr/local/libexec/umi-ffmpeg
emulator=()
case $(uname -m) in
    x86_64)
        qemu=$(command -v qemu-aarch64-static) || {
            echo 'Install qemu-user-static to check the native FFmpeg runtime.' >&2
            exit 1
        }
        "$qemu" --version
        scratch=$(mktemp -d -- "$root/.umi-ffmpeg-check.XXXXXXXX")
        trap 'rm -rf -- "$scratch"' EXIT
        chmod 755 -- "$scratch"
        install -m755 -- "$qemu" "$scratch/qemu-aarch64-static"
        emulator=("${scratch#"$root"}/qemu-aarch64-static")
        ;;
    aarch64) ;;
    *) echo 'Use an x86_64 or ARM64 Linux builder.' >&2; exit 2 ;;
esac

for tool in ffmpeg ffprobe; do
    echo "Checking staged $tool with the image loader and libraries"
    timeout 30 env -i LD_BIND_NOW=1 /usr/sbin/chroot --userspec=+65534:+65534 --groups='' \
        "$root" "${emulator[@]}" "$tool_dir/$tool" -version
done
