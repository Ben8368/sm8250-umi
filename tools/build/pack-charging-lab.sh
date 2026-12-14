#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Build an ABL v2 charging probe with a RAM-only diagnostic userspace.
set -euo pipefail
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
if [[ ${1:-} == --help || ${1:-} == -h ]]; then
    echo "Usage: $0 LAB_BUILD STOCK_DTBO DTBO_INDEX NEW_OUTPUT_DIR"
    exit 0
fi
[[ $# == 4 && $3 =~ ^[0-9]+$ ]] || { echo "See $0 --help" >&2; exit 2; }
work=$(realpath -e -- "$1")
dtbo=$(realpath -e -- "$2")
index=$3
out=$(realpath -m -- "$4")
identity=$(python3 -B "$repo/tools/build/charging-lab-evidence.py" verify "$repo" "$work")
read -r profile rx commit <<< "$identity"
source "$repo/platforms/qualcomm/sm8250/kernel/source.sh"
evidence=$work/evidence
kernel=$evidence/kernel
template=$work/${umi_boot_donor_url##*/}
printf '%s  %s\n' "$umi_boot_donor_sha256" "$template" | sha256sum -c -
board=$repo/devices/xiaomi/umi
[[ ! -e $out && ! -L $out ]] || { echo 'Output directory must not exist.' >&2; exit 2; }
scratch=$(mktemp -d -- "${out}.work.XXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
result=$scratch/result
mkdir -- "$result"
{
    printf '%s  dtbo-index-%s\n' "$(sha256sum < "$dtbo" | cut -d ' ' -f1)" "$index"
    python3 -B "$board/boot/abl/tools/check-installed-dtbo.py" "$dtbo" "$index" "$kernel/boot-csot.dtb" --protect-live
} | tee "$result/dtbo-preflight.txt"
printf '%s  %s\n' "$umi_boot_donor_sha256" "${template##*/}" > "$result/boot-donor.sha256"
source=$scratch/display-90
mkdir -- "$source"
git -C "$repo" archive "$commit:platforms/qualcomm/sm8250/sources/display-90" kernel tools | tar -xf - -C "$source"
(cd "$source"; python3 -B -c 'from tools.source_layout import RESCUE_FILES; print("\n".join(RESCUE_FILES))') > "$scratch/rescue-sources"
mapfile -t sources < "$scratch/rescue-sources"
compiler=${CROSS_COMPILE:-aarch64-linux-gnu-}gcc
"$compiler" --version > "$result/rescue-toolchain.txt"
"$compiler" -Os -static -s -Wall -Wextra -Werror -o "$scratch/init" "${sources[@]/#/$source/kernel/}"
python3 -B "$source/tools/make_initramfs.py" --init "$scratch/init" --output "$scratch/ramdisk.gz"
image=$kernel/arch/arm64/boot/Image
packer=$repo/boot/formats/android-boot-v2/pack-abl-v2.py
limit=$(python3 -B - "$packer" "$template" <<'PY_WINDOW'
import runpy
import sys

with open(sys.argv[2], 'rb') as stream:
    _, (kernel, ramdisk, _), _ = runpy.run_path(sys.argv[1])['layout'](stream.read(4096))
if ramdisk <= kernel:
    raise SystemExit('Invalid ABL kernel load window')
print(ramdisk - kernel)
PY_WINDOW
)
gzip -n -9 -c "$image" > "$scratch/kernel.gz"
if (( $(stat -c %s -- "$scratch/kernel.gz") > limit )); then
    command -v libdeflate-gzip >/dev/null || {
        echo "Kernel gzip exceeds the $limit-byte ABL window. Install libdeflate-tools." >&2
        exit 1
    }
    libdeflate-gzip -12 -c < "$image" > "$scratch/kernel.gz"
fi
boot=boot-umi-${profile}-rx-${rx}.img
python3 -B - "$packer" "$template" "$scratch/kernel.gz" "$scratch/ramdisk.gz" \
    "$kernel/boot-csot.dtb" "$kernel/native-display-cmdline" "$scratch/$boot" <<'PY_BOOT'
from pathlib import Path
import runpy
import sys

packer, donor, kernel, ramdisk, dtb, cmdline, out = map(Path, sys.argv[1:])
with donor.open('rb') as source:
    header = source.read(4096)
image = runpy.run_path(str(packer))['pack_boot'](
    header, kernel.read_bytes(), ramdisk.read_bytes(), dtb.read_bytes(), cmdline.read_bytes().rstrip(b'\n'))
with out.open('xb') as output:
    output.write(image)
PY_BOOT
if (( $(stat -c %s -- "$scratch/$boot") > 128 * 1024 * 1024 )); then
    echo 'Boot image exceeds the Umi boot size limit.' >&2
    exit 1
fi
unpack_bootimg --boot_img "$scratch/$boot" --out "$scratch/unpacked" > "$result/boot-layout.txt"
gzip -dc "$scratch/unpacked/kernel" | cmp "$image" -
cmp "$scratch/ramdisk.gz" "$scratch/unpacked/ramdisk"
cmp "$kernel/boot-csot.dtb" "$scratch/unpacked/dtb"
cp "$evidence/"{build.log,project.sha,project-status.txt,kernel-source.tsv,armbian-patches.tsv,profile,kernel-toolchain.txt,wireless-rx-profile} "$result/"
cp "$kernel/.config" "$result/"
cp "$kernel/SHA256SUMS" "$result/kernel-payload.sha256"
if [[ $rx != off ]]; then
    cp "$evidence/wireless-rx-source.sha256" "$result/"
fi
if [[ -f $evidence/actions.tsv ]]; then
    cp "$evidence/actions.tsv" "$result/"
fi
mv -- "$scratch/$boot" "$result/$boot"
(
    cd "$result"
    find . -maxdepth 1 -type f ! -name SHA256SUMS -print0 |
        LC_ALL=C sort -z | xargs -0 sha256sum > SHA256SUMS
    sha256sum -c SHA256SUMS
)
# Publish only the verified bundle, without replacing a concurrently created output.
mv -T -n -- "$result" "$out"
[[ ! -e $result ]] || { echo 'Output directory appeared during packing.' >&2; exit 1; }
