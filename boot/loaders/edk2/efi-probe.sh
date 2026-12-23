# SPDX-License-Identifier: GPL-2.0-only
# Inserted after the archived RAM probe mounts proc and sysfs.
efi=no
args=no
chosen=no
[ -d /sys/firmware/efi ] && efi=yes
case " $(cat /proc/cmdline) " in
    *" umi_efi=ram2 "*) args=yes ;;
esac
dt=/sys/firmware/devicetree/base/chosen
if [ -s "$dt/linux,uefi-system-table" ] && [ -s "$dt/linux,uefi-mmap-start" ] &&
   [ -s "$dt/linux,uefi-mmap-size" ]; then
    chosen=yes
fi
outer=no
if [ -e "$dt/linux,initrd-start" ] || [ -e "$dt/linux,initrd-end" ]; then
    outer=yes
fi
log "EFI_RAM2 pid=$$ cmdline=$args sysfs=$efi chosen=$chosen outer=$outer"
dmesg | while IFS= read -r entry; do
    case "$entry" in
        *"efi: EFI v"*|*"efi: UEFI v"*|*"efi: mem"*|*"efi: Failed"*|*"EFI stub:"*|\
        *"fastrpc"*|*"Reserved memory:"*|*"reserved mem:"*|*"cma: Reserved"*)
            log "EFI_RAM2 kmsg $entry" ;;
    esac
done
