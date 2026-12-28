#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
case ${1:-} in
    --help|-h) printf 'Usage: %s native ARGS...\n' "$0" ;;
    native) shift; exec "${FNOS_PYTHON:-python3}" -B "$repo/distributions/fnos/scripts/native-rootfs.py" verify "$@" ;;
    *) echo 'Select native; see --help.' >&2; exit 2 ;;
esac
