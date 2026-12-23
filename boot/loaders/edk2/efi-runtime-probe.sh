# SPDX-License-Identifier: GPL-2.0-only
# Inserted into the RAM-only PID 1 report after the EFI memory table.
log "EFI_RUNTIME cmdline=$(cat /proc/cmdline)"
dmesg | while IFS= read -r line; do
    case "$line" in
        *"Remapping and enabling EFI services"*|*"EFI runtime"*|*"EFI Runtime"*|*"efi: Failed"*)
            log "EFI_RUNTIME kmsg $line" ;;
    esac
done

# Forward the two restart events to printk so the ramoops console can
# retain them after a reboot. QEMU virt exposes the same events on UART.
tracing=/sys/kernel/tracing
if [ "$(cat /proc/sys/kernel/tracepoint_printk)" = 1 ] &&
   mount -t tracefs tracefs "$tracing" &&
   printf 'p:umi_efi_reset virt_efi_reset_system\n' >>"$tracing/kprobe_events" &&
   printf 'p:umi_restart_fallback do_kernel_restart\n' >>"$tracing/kprobe_events" &&
   printf '1\n' >"$tracing/events/kprobes/umi_efi_reset/enable" &&
   printf '1\n' >"$tracing/events/kprobes/umi_restart_fallback/enable"; then
    log 'EFI_RUNTIME restart probes armed'
else
    log 'EFI_RUNTIME restart probes unavailable'
fi
