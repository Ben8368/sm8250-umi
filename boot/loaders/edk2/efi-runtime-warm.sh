#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Called by the RAM-only probe at the restart deadline.
request_warm_reset() {
    tracing=/sys/kernel/tracing
    mode=/sys/kernel/reboot/mode
    if [ ! -r "$mode" ] || [ ! -w "$mode" ] ||
       [ "$(cat "$tracing/events/kprobes/umi_efi_reset/enable" 2>/dev/null)" != 1 ] ||
       [ "$(cat "$tracing/events/kprobes/umi_restart_fallback/enable" 2>/dev/null)" != 1 ]; then
        log 'EFI_RUNTIME warm reset not requested: mode or restart probes unavailable'
        return 1
    fi
    if ! printf '%s\n' 'p:umi_efi_reset_type virt_efi_reset_system type=%x0:u32' >>"$tracing/kprobe_events" ||
       ! printf '1\n' >"$tracing/events/kprobes/umi_efi_reset_type/enable"; then
        log 'EFI_RUNTIME warm reset not requested: reset type probe unavailable'
        return 1
    fi
    if ! printf 'warm\n' >"$mode" || [ "$(cat "$mode")" != warm ]; then
        log 'EFI_RUNTIME warm reset not requested: could not set reboot mode'
        return 1
    fi
    log 'EFI_RUNTIME requesting warm reset'
    return 0
}
