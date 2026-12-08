#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
set -euo pipefail

if (( $# != 2 )); then
    echo "Usage: $0 FFmpeg-source.tar.gz /path/to/mediasrv-venus.so" >&2
    exit 2
fi
src_archive=$(realpath -- "$1")
output=$(realpath -m -- "$2")
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
compiler=${CROSS_COMPILE:-aarch64-linux-gnu-}
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT

"${FNOS_PYTHON:-python3}" -B "$script_dir/../../../../../tools/source/archive_lock.py" ffmpeg --archive "$src_archive"
mkdir "$work/src"
tar -xzf "$src_archive" -C "$work/src" --strip-components=1
cd "$work/src"
./configure --arch=aarch64 --target-os=linux --enable-cross-compile --cross-prefix="$compiler" \
    --disable-autodetect --disable-everything --disable-programs >/dev/null
cat > "$work/symbols.map" <<'EOF'
LIBAVCODEC_62 {
    global:
        avcodec_alloc_context3;
        avcodec_free_context;
        avcodec_open2;
        avcodec_receive_packet;
    local: *;
};
EOF
"${compiler}gcc" -I "$work/src" -O2 -Wall -Wextra -Werror -fPIC -shared \
    -Wl,-z,defs,--version-script="$work/symbols.map" \
    "$script_dir/mediasrv-venus.c" -o "$output" -ldl -pthread
sha256sum "$output"
"${compiler}objdump" -T "$output" | grep 'LIBAVCODEC_62'
