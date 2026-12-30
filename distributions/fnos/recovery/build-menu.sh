#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
[[ $# == 1 && ! -e $1 && ! -L $1 ]] || {
    echo "Usage: $0 NEW_MENU" >&2
    exit 2
}
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
ui=$here/../../../devices/xiaomi/umi/menu
work=$(mktemp -d)
trap 'rm -f "$work/umi-assets.h"; rmdir "$work"' EXIT
python3 "$ui/assets.py" > "$work/umi-assets.h"
"${CROSS_COMPILE:-aarch64-linux-gnu-}gcc" \
    -static -O2 -D_GNU_SOURCE -Wall -Wextra -Werror -I"$ui" -I"$work" \
    -Wl,--build-id=none -s -o "$1" "$here/menu.c" "$ui/umi-ui.c"
