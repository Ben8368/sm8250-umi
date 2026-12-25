#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0+
# Umi CSOT RAM diagnostic only. No device operations.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../../.." && pwd)
board=$repo/devices/xiaomi/umi
platform=$repo/platforms/qualcomm/sm8250
lock=$here/source-lock.json
field() {
    python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$lock" "$1"
}
commit=$(field revision)
if [[ $# != 4 ]]; then
    echo "usage: $0 u-boot.tar.gz boot-donor.img dtbo.img NEW_OUTPUT_DIR" >&2
    exit 2
fi
archive=$(realpath "$1")
donor=$(realpath "$2")
dtbo=$(realpath "$3")
mkdir "$4"
out=$(realpath "$4")
cd "$out"
verify() {
    printf '%s  %s\n' "$1" "$2" | sha256sum -c -
}
verify "$(field sha256)" "$archive"
verify "$(sed -n 's/^umi_boot_donor_sha256=//p' "$platform/kernel/source.sh")" "$donor"
verify ddeb27e95d213d4739178447b8bc33668add42988cef554de9f2b5da8dbddefd "$dtbo"
export CROSS_COMPILE=aarch64-linux-gnu-
export SOURCE_DATE_EPOCH=0 LC_ALL=C
mkdir src
tar -xzf "$archive" -C src --strip-components=1 "u-boot-$commit"
cd src
patch -p1 --fuzz=0 < "$here/umi.patch"
patch -p1 --fuzz=0 < "$here/ufs-icc.patch"
patch -p1 --fuzz=0 < "$here/ufs-link.patch"
patch -p1 --fuzz=0 < "$here/ufs-ref-readonly.patch"
cp "$here/sm8250-ufs.c" drivers/interconnect/qcom/
cp "$here"/umi.{config,env} board/qualcomm/
make qcom_defconfig qcom-phone.config umi.config
make -j"$(nproc)" u-boot-nodtb.bin
cp .config "$out/umi.config.resolved"
for option in INTERCONNECT_QCOM_RPMH DM_REGULATOR_QCOM_RPMH CLK_QCOM_RPMH USB_FUNCTION_ACM USB_DWC3_GADGET CMD_UFS CMD_SCSI CMD_PART UFS_QCOM \
              CMD_FAT FS_FAT CMD_FS_GENERIC FS_BTRFS CMD_BTRFS CMD_CRC32 ZSTD \
              PHY_QCOM_QMP_UFS EFI_PARTITION ENV_IS_NOWHERE CONSOLE_MUX CMD_RUN; do
    grep -qx "CONFIG_$option=y" .config || { echo "missing $option"; exit 1; }
done
for option in USB_FUNCTION_MASS_STORAGE USB_FUNCTION_FASTBOOT CMD_USB_MASS_STORAGE \
              FASTBOOT CMD_FASTBOOT CMD_DFU DFU EFI_LOADER BOOTSTD CMD_SAVEENV \
              BOOT_RETRY USE_PREBOOT CMD_BOOTMENU CMD_GPT MMC FAT_WRITE FAT_RENAME \
              CMD_EXT4_WRITE EXT4_WRITE CMD_BOOTI; do
    if grep -qx "CONFIG_$option=y" .config; then
        echo "unexpected $option" >&2
        exit 1
    fi
done
${CROSS_COMPILE}nm u-boot > "$out/symbols"
grep -q 'qnoc_sm8250_ufs$' "$out/symbols" || { echo "missing SM8250 ICC driver"; exit 1; }
for symbol in btrfs_probe do_ls do_load _u_boot_list_2_cmd_2_crc32 _u_boot_list_2_cmd_2_btrsubvol; do
    grep -q " ${symbol}$" "$out/symbols" || { echo "missing $symbol" >&2; exit 1; }
done
if grep -E ' (scsi_write|scsi_erase|do_ums|do_fastboot|do_bootefi|do_booti)(\.|$)' "$out/symbols"; then
    exit 1
fi

# Keep the Linux input intact. These two downstream labels are absent upstream.
dts=$board/kernel/dts
sed -E '/^&pm8150b_(charger|fg) \{/,/^\};/d' "$dts/sm8250-xiaomi-umi-common.dtsi" > "$out/umi.dtsi"
sed 's/sm8250-xiaomi-umi-common.dtsi/umi.dtsi/' "$dts/sm8250-xiaomi-umi-csot.dts" > "$out/umi.dts"
# SM8250 pinctrl names its first special pin (180) ufs_reset.
cat >> "$out/umi.dts" <<'DTS'

&ufs_mem_hc {
    reset-gpios = <&tlmm 180 GPIO_ACTIVE_LOW>;
};
DTS
cpp -nostdinc -I dts/upstream/include -I dts/upstream/src/arm64/qcom -undef -D__DTS__ \
    -x assembler-with-cpp "$out/umi.dts" > "$out/umi.pp"
cd "$out"
dtc -q -@ -I dts -O dtb -o raw.dtb umi.pp
packer=$repo/boot/formats/android-boot-v2/pack-abl-v2.py
python3 "$here/image.py" "$packer" "$donor"
python3 "$board/kernel/scripts/abl-display.py" raw.dtb umi.dtb \
    "$platform/sources/display-90/kernel/umi-csot-dtbo-targets.txt" donor.dtb
python3 "$board/boot/abl/tools/check-installed-dtbo.py" "$dtbo" all umi.dtb --protect-live
python3 "$here/image.py" "$packer" "$donor" --pack
dpkg-query -W > packages.tsv
sha256sum "$archive" "$donor" "$dtbo" "$lock" "$here"/*.{config,env,patch,sh,py,c} "$dts"/sm8250-xiaomi-umi-{csot.dts,common.dtsi} \
    "$packer" "$board/kernel/scripts/abl-display.py" "$board/boot/abl/tools/check-installed-dtbo.py" \
    "$platform/sources/display-90/kernel/umi-csot-dtbo-targets.txt" src/u-boot-nodtb.bin \
    umi.config.resolved umi.dtb packages.tsv umi-serial.img > SHA256SUMS
sha256sum -c SHA256SUMS
