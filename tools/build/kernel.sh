#!/usr/bin/env bash
set -euo pipefail
scripts=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
case ${1:-} in
    --help|-h)
        printf 'Usage: [UMI_KERNEL_VERSION=locked|auto|auto-6.18|6.18.x|7.3.x] ./tools/build/kernel.sh MAIN_BOOT_IMG NEW_LINUX_WORK_DIR\n'
        printf '       ./tools/build/kernel.sh query [locked|auto|auto-6.18|6.18.x|7.3.x]\n'
        printf '       auto selects 7.3.y (lab); native builds default to auto-6.18.\n'
        exit 0
        ;;
    query)
        if (($# > 2)); then
            echo 'Usage: ./tools/build/kernel.sh query [locked|auto|auto-6.18|6.18.x|7.3.x]' >&2
            exit 2
        fi
        source "$scripts/../../platforms/qualcomm/sm8250/kernel/source.sh"
        resolve_umi_linux "${2:-auto}" "${UMI_LINUX_PIN:-}"
        exit
        ;;
esac
exec bash "$scripts/build-kernel.sh" "$@"
