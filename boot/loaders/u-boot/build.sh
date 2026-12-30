#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0+
# Umi CSOT experimental images. No device operations.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../../.." && pwd)
board=$repo/devices/xiaomi/umi
abl=$board/boot/abl
ui=$board/menu
source "$abl/baseline/donor.sh"
lock=$here/source-lock.json
field() {
    python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$lock" "$1"
}
commit=$(field revision)
if [[ $# != 4 && $# != 5 && $# != 6 ]]; then
    echo "usage: $0 u-boot.tar.gz boot-donor.img dtbo.img NEW_OUTPUT_DIR [diagnostic|efi-lab|efi-media|efi-touch|efi-slots|efi-trial|efi-persistent SLOT_ENV|efi-recovery BUNDLE_DIR|efi-recovery-serial BUNDLE_DIR]" >&2
    exit 2
fi
profile=${5:-diagnostic}
case "$profile" in
    diagnostic|efi-lab|efi-media|efi-touch|efi-slots|efi-trial) [[ $# == 4 || $# == 5 ]] || exit 2 ;;
    efi-persistent|efi-recovery|efi-recovery-serial) [[ $# == 6 ]] || exit 2 ;;
    *) echo "unknown U-Boot profile: $profile" >&2; exit 2 ;;
esac
archive=$(realpath "$1")
donor=$(realpath "$2")
dtbo=$(realpath "$3")
if [[ $profile == efi-persistent ]]; then
    slot_env=$(realpath "$6")
fi
if [[ $profile == efi-recovery* ]]; then
    recovery_bundle=$(realpath "$6")
fi
mkdir -p -- "$(dirname -- "$4")"
mkdir -- "$4"
out=$(realpath "$4")
cd "$out"
verify() {
    printf '%s  %s\n' "$1" "$2" | sha256sum -c -
}
verify "$(field sha256)" "$archive"
verify "$umi_boot_donor_sha256" "$donor"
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
if [[ $profile == efi-* ]]; then
    patch -p1 --fuzz=0 < "$here/efi-path-readonly.patch"
fi
cp "$here/sm8250-ufs.c" drivers/interconnect/qcom/
cp "$here"/umi.{config,env} board/qualcomm/
if [[ $profile == efi-* ]]; then
    cp "$here/efi-lab.config" board/qualcomm/
    efi_configs=(efi-lab.config)
    if [[ $profile == efi-touch || $profile == efi-recovery ]]; then
        patch -p1 --fuzz=0 < "$here/efi-touch.patch"
        cp "$here"/umi-{touch,menu}.{c,h} "$ui"/umi-ui.{c,h} cmd/
        python3 "$ui/assets.py" > cmd/umi-assets.h
        cp "$ui/DejaVu-LICENSE.txt" "$out/"
        printf '\nobj-y += umi-touch.o umi-menu.o umi-ui.o\n' >> cmd/Makefile
    fi
    if [[ $profile == efi-media || $profile == efi-touch ]]; then
        cp "$here/efi-media.config" board/qualcomm/
        efi_configs+=(efi-media.config)
        if [[ $profile == efi-touch ]]; then
            cp "$here/efi-touch.config" board/qualcomm/
            efi_configs+=(efi-touch.config)
            sed -E '/^(bootcmd|serial_gadget|stdin|stdout|stderr)=/d' "$here/umi.env" > board/qualcomm/umi.env
            cat "$here/efi-touch.env" >> board/qualcomm/umi.env
        fi
    elif [[ $profile == efi-persistent ]]; then
        python3 "$here/make-persistent-env.py" "$slot_env" board/qualcomm/umi.env
    elif [[ $profile == efi-recovery-serial ]]; then
        cat "$here/umi.env" "$here/efi-lab.env" "$here/efi-recovery.env" > board/qualcomm/umi.env
        sed -n '/^umi_scan=/p' "$here/efi-slots.env" >> board/qualcomm/umi.env
    elif [[ $profile == efi-slots || $profile == efi-trial || $profile == efi-recovery ]]; then
        if [[ $profile == efi-recovery ]]; then
            printf '\nCFLAGS_umi-menu.o += -DUMI_RECOVERY_MENU\n' >> cmd/Makefile
            cp "$here"/efi-{media,touch}.config board/qualcomm/
            efi_configs+=(efi-media.config efi-touch.config)
        fi
        cp "$here/umi-slot.c" cmd/
        printf '\nobj-y += umi-slot.o\n' >> cmd/Makefile
        {
            sed -E '/^(bootcmd|bootdelay)=/d' "$here/umi.env"
            sed -E '/^umi_efi_(current|previous)=/d' "$here/efi-lab.env"
            if [[ $profile == efi-trial || $profile == efi-recovery ]]; then
                printf '\nCFLAGS_umi-slot.o += -DUMI_TRIAL\n' >> cmd/Makefile
                sed -e 's/^umi_auto=/umi_stable=/' -e '/^umi_args=/s/$/ umi.policy=trial1 umi.slot=${umi_digest} umi.bootargs=1 umi.request=2 ${umi_trial_diag}/' "$here/efi-slots.env"
                cat "$here/efi-trial.env"
            else
                cat "$here/efi-slots.env"
            fi
            if [[ $profile == efi-recovery ]]; then
                cat "$here/efi-recovery.env"
            fi
        } > board/qualcomm/umi.env
        if [[ $profile == efi-recovery ]]; then
            sed -i -E '/^(bootcmd|bootdelay|stdin|stdout|stderr|serial_gadget)=/d' board/qualcomm/umi.env
            cat "$here/efi-touch.env" >> board/qualcomm/umi.env
            sed -i 's/^bootcmd=umi_menu$/bootcmd=if umi_menu; then echo Umi menu exited; else run umi_default; fi/' board/qualcomm/umi.env
        fi
    else
        cat "$here/umi.env" "$here/efi-lab.env" > board/qualcomm/umi.env
    fi
    if [[ $profile == efi-recovery* ]]; then
        cp "$here/umi-recovery.c" cmd/
        python3 "$repo/distributions/fnos/recovery/build.py" header "$recovery_bundle" > cmd/umi-recovery-data.h
        printf '\nobj-y += umi-recovery.o\n' >> cmd/Makefile
    fi
    make qcom_defconfig qcom-phone.config umi.config "${efi_configs[@]}"
else
    make qcom_defconfig qcom-phone.config umi.config
fi
make -j"$(nproc)" u-boot-nodtb.bin
cp .config "$out/umi.config.resolved"
for option in INTERCONNECT_QCOM_RPMH DM_REGULATOR_QCOM_RPMH CLK_QCOM_RPMH USB_DWC3_GADGET CMD_UFS CMD_SCSI CMD_PART UFS_QCOM \
              CMD_FAT FS_FAT CMD_FS_GENERIC FS_BTRFS CMD_BTRFS CMD_CRC32 ZSTD \
              PHY_QCOM_QMP_UFS EFI_PARTITION ENV_IS_NOWHERE CONSOLE_MUX CMD_RUN; do
    grep -qx "CONFIG_$option=y" .config || { echo "missing $option"; exit 1; }
done
if [[ $profile == efi-touch || $profile == efi-recovery ]]; then
    for option in VIDEO_SIMPLE CONSOLE_ROTATION PINCTRL_FULL PINCONF DM_I2C DM_I2C_GPIO \
                  BUTTON_GPIO BUTTON_QCOM_PMIC BUTTON_KEYBOARD BUTTON_REMAP_PHONE_KEYS \
                  USB_HOST USB_XHCI_DWC3 USB_STORAGE DM_REGULATOR_QCOM_USB_VBUS; do
        grep -qx "CONFIG_$option=y" .config || { echo "missing $option" >&2; exit 1; }
    done
    if grep -Eq '^CONFIG_(USB_FUNCTION_ACM|USB_GADGET_DOWNLOAD)=y$' .config; then
        echo "unexpected USB download support in host profile" >&2
        exit 1
    fi
else
    grep -qx 'CONFIG_USB_FUNCTION_ACM=y' .config
fi
for option in USB_FUNCTION_MASS_STORAGE USB_FUNCTION_FASTBOOT CMD_USB_MASS_STORAGE \
              FASTBOOT CMD_FASTBOOT CMD_DFU DFU CMD_SAVEENV \
              BOOT_RETRY USE_PREBOOT CMD_BOOTMENU CMD_GPT MMC FAT_WRITE FAT_RENAME \
              CMD_EXT4_WRITE EXT4_WRITE; do
    if grep -qx "CONFIG_$option=y" .config; then
        echo "unexpected $option" >&2
        exit 1
    fi
done
if [[ $profile == efi-media || $profile == efi-touch || $profile == efi-recovery ]]; then
    for option in BOOTSTD CMD_BOOTFLOW_FULL BOOTMETH_EFILOADER BOOTMETH_EFI_BOOTMGR; do
        grep -qx "CONFIG_$option=y" .config || { echo "missing $option" >&2; exit 1; }
    done
    for option in BOOTSTD_BOOTCOMMAND BOOTMETH_SCRIPT BOOTMETH_DISTRO BOOTMETH_EXTLINUX BOOTMETH_EXTLINUX_PXE; do
        if grep -qx "CONFIG_$option=y" .config; then
            echo "unexpected $option" >&2
            exit 1
        fi
    done
elif grep -qx 'CONFIG_BOOTSTD=y' .config; then
    echo "unexpected BOOTSTD" >&2
    exit 1
fi
${CROSS_COMPILE}nm u-boot > "$out/symbols"
grep -q 'qnoc_sm8250_ufs$' "$out/symbols" || { echo "missing SM8250 ICC driver"; exit 1; }
for symbol in btrfs_probe do_ls do_load _u_boot_list_2_cmd_2_crc32 _u_boot_list_2_cmd_2_btrsubvol; do
    grep -q " ${symbol}$" "$out/symbols" || { echo "missing $symbol" >&2; exit 1; }
done
if [[ $profile == efi-slots || $profile == efi-trial || $profile == efi-recovery ]]; then
    grep -qx 'CONFIG_LIB_UUID=y' .config
    grep -q ' _u_boot_list_2_cmd_2_umi_slot$' "$out/symbols"
fi
if [[ $profile == efi-trial || $profile == efi-recovery ]]; then
    for option in WDT WDT_QCOM CMD_WDT SYSRESET_CMD_RESET; do
        grep -qx "CONFIG_$option=y" .config
    done
fi
if [[ $profile == efi-recovery* ]]; then
    grep -q ' _u_boot_list_2_cmd_2_umi_recovery$' "$out/symbols"
fi
if [[ $profile == efi-media || $profile == efi-touch ]]; then
    grep -q ' _u_boot_list_2_cmd_2_bootflow$' "$out/symbols"
fi
if [[ $profile == efi-touch || $profile == efi-recovery ]]; then
    grep -q ' _u_boot_list_2_cmd_2_umi_menu$' "$out/symbols"
    grep -q ' _u_boot_list_2_driver_2_umi_fts$' "$out/symbols"
fi
if [[ $profile == efi-* ]]; then
    for option in EFI_LOADER EFI_BINARY_EXEC EFI_BOOTMGR EFI_LOAD_FILE2_INITRD \
                  EFI_VARIABLE_NO_STORE CMD_BOOTEFI CMD_BOOTEFI_BINARY CMD_BOOTEFI_BOOTMGR \
                  CMD_BOOTI CMD_HASH HASH_VERIFY SHA256 CMD_FDT CMD_ITEST HUSH_PARSER CMD_EFIDEBUG; do
        grep -qx "CONFIG_$option=y" .config || { echo "missing $option" >&2; exit 1; }
    done
    grep -q ' do_bootefi$' "$out/symbols" || { echo "missing bootefi" >&2; exit 1; }
else
    for option in EFI_LOADER CMD_BOOTI; do
        if grep -qx "CONFIG_$option=y" .config; then
            echo "unexpected $option" >&2
            exit 1
        fi
    done
fi
if grep -E ' (scsi_write|scsi_erase|do_ums|do_fastboot)(\.|$)' "$out/symbols"; then
    exit 1
fi

# Keep the Linux input intact. These two downstream labels are absent upstream.
dts=$board/hardware/dts
sed -E '/^&pm8150b_(charger|fg) \{/,/^\};/d' "$dts/sm8250-xiaomi-umi-common.dtsi" > "$out/umi.dtsi"
sed 's/sm8250-xiaomi-umi-common.dtsi/umi.dtsi/' "$dts/sm8250-xiaomi-umi-csot.dts" > "$out/umi.dts"
# SM8250 pinctrl names its first special pin (180) ufs_reset.
cat >> "$out/umi.dts" <<'DTS'

&ufs_mem_hc {
    reset-gpios = <&tlmm 180 GPIO_ACTIVE_LOW>;
};
DTS
if [[ $profile == efi-trial || $profile == efi-recovery ]]; then
    cat >> "$out/umi.dts" <<'DTS'
/ {
    reserved-memory {
        umi-trial@b03fe000 {
            compatible = "xiaomi,umi-trial";
            reg = <0 0xb03fe000 0 0x1000>;
            no-map;
        };
    };
};
DTS
fi
if [[ $profile == efi-touch || $profile == efi-recovery ]]; then
    cat "$here/efi-touch.dtsi" >> "$out/umi.dts"
fi
cpp -nostdinc -I dts/upstream/include -I dts/upstream/src/arm64/qcom -undef -D__DTS__ \
    -x assembler-with-cpp "$out/umi.dts" > "$out/umi.pp"
cd "$out"
dtc -q -@ -I dts -O dtb -o raw.dtb umi.pp
packer=$repo/boot/formats/android-boot-v2/pack-abl-v2.py
python3 "$here/image.py" "$packer" "$donor"
python3 "$abl/tools/abl-display.py" raw.dtb umi.dtb \
    "$abl/baseline/umi-csot-dtbo-targets.txt" donor.dtb
python3 "$abl/tools/check-installed-dtbo.py" "$dtbo" all umi.dtb --protect-live
if [[ $profile == efi-recovery* ]]; then
    python3 "$here/image.py" "$packer" "$donor" --pack --recovery-env "$out/src/board/qualcomm/umi.env"
elif [[ $profile == efi-persistent || $profile == efi-slots || $profile == efi-trial ]]; then
    python3 "$here/image.py" "$packer" "$donor" --pack --persistent-env "$out/src/board/qualcomm/umi.env"
elif [[ $profile == efi-touch ]]; then
    python3 "$here/image.py" "$packer" "$donor" --pack --touch
else
    python3 "$here/image.py" "$packer" "$donor" --pack
fi
dpkg-query -W > packages.tsv
sha256sum "$archive" "$donor" "$dtbo" "$lock" "$here"/*.{config,env,patch,sh,py,c,h,dtsi} "$dts"/sm8250-xiaomi-umi-{csot.dts,common.dtsi} \
    "$packer" "$abl/tools/abl-display.py" "$abl/tools/check-installed-dtbo.py" "$abl/baseline/donor.sh" \
    "$abl/baseline/umi-csot-dtbo-targets.txt" src/u-boot-nodtb.bin \
    umi.config.resolved umi.dtb src/board/qualcomm/umi.env packages.tsv umi-serial.img > SHA256SUMS
if [[ $profile == efi-recovery* ]]; then
    sha256sum "$recovery_bundle/recovery.bin" "$recovery_bundle/recovery.json" \
        src/cmd/umi-recovery-data.h "$repo/distributions/fnos/recovery/build.py" \
        "$repo/distributions/fnos/recovery/init" >> SHA256SUMS
fi
if [[ $profile == efi-persistent ]]; then
    sha256sum "$slot_env" src/board/qualcomm/umi.env >> SHA256SUMS
fi
if [[ $profile == efi-touch || $profile == efi-recovery ]]; then
    sha256sum "$ui"/{assets.py,umi-ui.c,umi-ui.h} DejaVu-LICENSE.txt src/cmd/umi-assets.h >> SHA256SUMS
fi
sha256sum -c SHA256SUMS
