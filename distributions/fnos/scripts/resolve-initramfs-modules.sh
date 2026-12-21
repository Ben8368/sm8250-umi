#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Read donor module basenames and resolve them against the target kernel only.
set -euo pipefail
root=$1
release=$2
tree=$root/lib/modules/$release
lookup() {
    modprobe --dirname "$root" --set-version "$release" --ignore-install --show-depends "$1"
}
failed=0
while IFS= read -r module; do
    name=${module%.ko}
    case "$name" in
        blake2b_generic|ipv6|xor-neon)
            # Preserve kernels which still ship the donor module.
            if deps=$(lookup "$name" 2>/dev/null); then
                printf '%s\n' "$deps"
                continue
            fi
            case "$name" in
                blake2b_generic)
                    if [[ -f $tree/kernel/crypto/blake2b.ko ]]; then name=blake2b; fi ;;
                ipv6)
                    if grep -Fxq 'CONFIG_IPV6=y' "$root/.config"; then continue; fi ;;
                xor-neon)
                    # ARM64 lib/raid/xor links xor-neon.o into xor.o.
                    if grep -Fxq 'kernel/lib/raid/xor/xor.ko' "$tree/modules.builtin" &&
                        grep -Eq ' [Tt] __xor_neon_2$' "$root/System.map"; then name=xor; fi ;;
            esac ;;
    esac
    lookup "$name" || failed=1
done
exit "$failed"
