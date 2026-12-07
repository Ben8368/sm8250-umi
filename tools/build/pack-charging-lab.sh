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
source "$repo/platforms/qualcomm/sm8250/kernel/source.sh"
profile=$(< "$work/evidence/profile")
case $profile in lab-60|lab-90) ;; *) echo 'A lab kernel build is required.' >&2; exit 2 ;; esac
kout=$work/kernel/csot-out
rx=$(< "$kout/wireless-rx-profile")
case $rx in off|observe|link|epp|buck) ;; *) exit 2 ;; esac
if [[ -f $work/evidence/wireless-rx-profile ]]; then
    cmp "$kout/wireless-rx-profile" "$work/evidence/wireless-rx-profile"
fi
cmp "$kout/.config" "$work/evidence/kernel/.config"
for file in arch/arm64/boot/Image boot-csot.dtb native-display-cmdline; do
    cmp "$kout/$file" "$work/evidence/kernel/$file"
done
[[ $(< "$kout/refresh") == "${profile#lab-}" ]]
[[ $(< "$kout/include/config/kernel.release") == "$(awk '{print $1}' "$kout/kernel-source.tsv")-csot-lab" ]]
cmp "$kout/kernel-source.tsv" "$work/evidence/kernel-source.tsv"
(cd "$work/evidence/kernel"; sha256sum -c SHA256SUMS)
(cd "$kout"; sha256sum -c SHA256SUMS)
template=$work/${umi_boot_donor_url##*/}
printf '%s  %s\n' "$umi_boot_donor_sha256" "$template" | sha256sum -c -
board=$repo/devices/xiaomi/umi
python3 -B "$board/boot/abl/tools/check-installed-dtbo.py" "$dtbo" "$index" "$kout/boot-csot.dtb" --protect-live

mkdir -- "$out"
scratch=$(mktemp -d -- "$out/.work.XXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
lab=$repo/platforms/qualcomm/sm8250/sources/board-lab
(cd "$lab"; python3 -B -c 'from tools.source_layout import RESCUE_FILES; print("\n".join(RESCUE_FILES))') > "$scratch/rescue-sources"
mapfile -t sources < "$scratch/rescue-sources"
"${CROSS_COMPILE:-aarch64-linux-gnu-}gcc" -Os -static -s -Wall -Wextra -Werror \
    -o "$scratch/init" "${sources[@]/#/$lab/kernel/}"
python3 -B "$lab/tools/make_initramfs.py" --init "$scratch/init" --output "$scratch/ramdisk.gz"
image=$kout/arch/arm64/boot/Image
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
    "$kout/boot-csot.dtb" "$kout/native-display-cmdline" "$scratch/$boot" <<'PY_BOOT'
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
unpack_bootimg --boot_img "$scratch/$boot" --out "$scratch/unpacked" > "$out/boot-layout.txt"
gzip -dc "$scratch/unpacked/kernel" | cmp "$image" -
cmp "$scratch/ramdisk.gz" "$scratch/unpacked/ramdisk"
cmp "$kout/boot-csot.dtb" "$scratch/unpacked/dtb"
cp "$work/evidence/"{project.sha,project-status.txt,kernel-source.tsv,armbian-patches.tsv,profile} "$out/"
cp "$kout/.config" "$kout/wireless-rx-profile" "$out/"
if [[ -f $kout/wireless-rx-source.sha256 ]]; then
    cp "$kout/wireless-rx-source.sha256" "$out/"
fi
mv -- "$scratch/$boot" "$out/$boot"
printf '%s  dtbo-index-%s\n' "$(sha256sum < "$dtbo" | cut -d ' ' -f1)" "$index" > "$out/dtbo-preflight.txt"
(cd "$out"; sha256sum -- "$boot" .config > SHA256SUMS; sha256sum -c SHA256SUMS)
