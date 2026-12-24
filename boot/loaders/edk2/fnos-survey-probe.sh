#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Temporary debug initramfs only. Run before udev moves /dev to the real root.
bb=/umi-survey/busybox

filter_survey() {
    hex='[0-9A-Fa-f]{8}'
    dec='[0-9]{1,3}'
    header="CR0=$hex ID0=$hex ID1=$hex"
    slot="slot=$dec SMR=$hex S2CR=$hex UFS=[0-3]"
    end="end groups=$dec active=$dec crc32=$hex"
    # Do not forward arbitrary console text or recursively relay old kmsg.
    "$bb" head -c 4194304 | "$bb" tr '\000' '\n' | "$bb" sed 's/\r$//' |
        "$bb" grep -E "^UMI_SMMU_SURVEY v2\.[12] (begin|$header|$slot|$end)$" |
        "$bb" head -n 263
}

relay() {
    file=$1
    source=$2
    if [ ! -f "$file" ] || [ "$("$bb" readlink -f "$file")" != "$file" ]; then
        printf '<5>UMI_RELAY %s unavailable\n' "$source" >/dev/kmsg
        return
    fi
    filter_survey <"$file" | {
        count=0
        while IFS= read -r line; do
            printf '<5>UMI_RELAY %s %s\n' "$source" "$line" >/dev/kmsg
            count=$((count + 1))
        done
        printf '<5>UMI_RELAY %s records=%s\n' "$source" "$count" >/dev/kmsg
    }
}

# The archive may be unrelated to the current boot. Always label it separately.
relay /root/var/lib/systemd/pstore/console-ramoops-0 archive
if "$bb" mount -t pstore -o ro,nosuid,nodev,noexec pstore /sys/fs/pstore; then
    relay /sys/fs/pstore/console-ramoops-0 current
    "$bb" umount /sys/fs/pstore
else
    printf '<5>UMI_RELAY current mount-failed\n' >/dev/kmsg
fi

# Preload before the real root can trigger ath11k_pci via udev or modules-load.
if /usr/sbin/modprobe qrtr && [ -d /sys/module/qrtr ]; then
    printf '<5>UMI_RELAY qrtr ready\n' >/dev/kmsg
else
    printf '<5>UMI_RELAY qrtr failed\n' >/dev/kmsg
fi
