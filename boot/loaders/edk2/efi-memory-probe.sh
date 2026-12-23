# SPDX-License-Identifier: GPL-2.0-only
# Capture the physical ranges and decoded attributes Linux received from EFI.
printf 'UMI_EFI_MEMORY_BEGIN\n' >>"$report"
dmesg | while IFS= read -r line; do
    case "$line" in
        *"efi: Processing EFI memory map:"*|*"efi:   0x"*"-0x"*) printf '%s\n' "$line" >>"$report" ;;
    esac
done
for prop in linux,uefi-mmap-start linux,uefi-mmap-size linux,uefi-mmap-desc-size linux,uefi-mmap-desc-ver; do
    if [ -r "$dt/$prop" ]; then
        printf '%s\n' "$prop" >>"$report"
        od -An -tx1 "$dt/$prop" >>"$report"
    fi
done
for node in "$dt"/../reserved-memory/*/; do
    [ -d "$node" ] || continue
    name=${node%/}
    printf 'reserved-memory/%s\n' "${name##*/}" >>"$report"
    for prop in reg size no-map reusable; do
        if [ -r "$node$prop" ]; then
            printf '%s\n' "$prop" >>"$report"
            od -An -tx1 "$node$prop" >>"$report"
        fi
    done
done
printf 'proc/iomem\n' >>"$report"
cat /proc/iomem >>"$report"
printf 'UMI_EFI_MEMORY_END\n' >>"$report"
