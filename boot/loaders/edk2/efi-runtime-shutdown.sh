#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Called by the RAM-only probe at the shutdown deadline.
request_efi_shutdown() {
    tracing=/sys/kernel/tracing
    if [ "$(cat "$tracing/events/kprobes/umi_efi_reset/enable" 2>/dev/null)" != 1 ] ||
       [ "$(cat "$tracing/events/kprobes/umi_restart_fallback/enable" 2>/dev/null)" != 1 ]; then
        log 'EFI_SHUTDOWN not requested: runtime probes unavailable'
        return 1
    fi
    if ! printf '%s\n' 'p:umi_efi_reset_type virt_efi_reset_system type=%x0:u32' >>"$tracing/kprobe_events" ||
       ! printf '%s\n' 'p:umi_efi_power_off efi_power_off' >>"$tracing/kprobe_events" ||
       ! printf '%s\n' 'p:umi_psci_power_off psci_sys_poweroff' >>"$tracing/kprobe_events" ||
       ! printf '1\n' >"$tracing/events/kprobes/umi_efi_reset_type/enable" ||
       ! printf '1\n' >"$tracing/events/kprobes/umi_efi_power_off/enable" ||
       ! printf '1\n' >"$tracing/events/kprobes/umi_psci_power_off/enable"; then
        log 'EFI_SHUTDOWN not requested: power-off probes unavailable'
        return 1
    fi
    log 'EFI_SHUTDOWN requesting power off'
    return 0
}
