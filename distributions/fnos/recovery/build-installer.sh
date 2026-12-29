#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
[[ $# == 1 && ! -e $1 && ! -L $1 ]] || {
    echo "Usage: $0 NEW_INSTALLER" >&2
    exit 2
}
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
"${CROSS_COMPILE:-aarch64-linux-gnu-}gcc" \
    -static -O2 -D_GNU_SOURCE -D_FILE_OFFSET_BITS=64 -Wall -Wextra -Werror \
    -Wl,--build-id=none -s -o "$1" "$here"/install{,-gpt,-image,-io}.c
