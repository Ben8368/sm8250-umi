#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Build the pinned standalone tools against the target libva ABI.
set -euo pipefail
if [[ ${1:-} == --help || ${1:-} == -h ]]; then
    echo "Usage: $0 FFmpeg-source.tar.gz NEW_OUTPUT_DIR"
    exit 0
fi
if (( $# != 2 )); then
    echo "Usage: $0 FFmpeg-source.tar.gz NEW_OUTPUT_DIR" >&2
    exit 2
fi
archive=$(realpath -e -- "$1")
[[ ! -e $2 && ! -L $2 ]] || { echo "Output already exists: $2" >&2; exit 2; }
output=$(realpath -m -- "$2")
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
repo=$(cd -- "$script_dir/../../../../.." && pwd)
case $(uname -m) in
    x86_64) compiler=${CROSS_COMPILE:-aarch64-linux-gnu-}
        unset PKG_CONFIG_PATH
        export PKG_CONFIG_LIBDIR=/usr/lib/aarch64-linux-gnu/pkgconfig:/usr/share/pkgconfig
        target_cflags="-isystem /usr/include/aarch64-linux-gnu -isystem /usr/include"
        target_ldflags="-Wl,-rpath-link,/usr/lib/aarch64-linux-gnu" ;;
    aarch64) compiler=${CROSS_COMPILE:-}; target_cflags=; target_ldflags= ;;
    *) echo 'Use an x86_64 or ARM64 Linux builder.' >&2; exit 2 ;;
esac
lock=$repo/tools/source/archive_lock.py
python=${FNOS_PYTHON:-python3}
metadata=$("$python" -B "$lock" ffmpeg --archive "$archive" version revision sha256)
IFS=$'\t' read -r tag revision archive_sha <<< "$metadata"
mkdir -p -- "$(dirname -- "$output")"
work=$(mktemp -d -- "$(dirname -- "$output")/.umi-ffmpeg.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/src"
install -d -m755 "$work/result"
tar -xzf "$archive" -C "$work/src" --strip-components=1
cd "$work/src"
patch_file=$script_dir/0001-v4l2-m2m-join-venus-h264-headers.patch
patch --batch --forward --fuzz=0 -p1 < "$patch_file"
"${compiler}gcc" --version
# libav* is linked into the tools; libva and libva-drm use the target ABI.
# Explicit checks prevent configure from silently dropping VA-API.
pkg-config --exists 'libva >= 0.35.0' libva-drm
if ! ./configure --pkg-config=pkg-config --arch=aarch64 --target-os=linux --enable-cross-compile --cross-prefix="$compiler" \
    --disable-autodetect --disable-doc --disable-debug --disable-network --disable-ffplay \
    --enable-v4l2-m2m --enable-vaapi --extra-cflags="$target_cflags" --extra-ldflags="$target_ldflags"; then
    tail -n 100 ffbuild/config.log >&2
    exit 1
fi
grep -Fx '#define CONFIG_VAAPI 1' config.h
grep -Fx '#define HAVE_VAAPI_DRM 1' config.h
grep -Fx '#define CONFIG_H264_V4L2M2M_ENCODER 1' config_components.h
grep -Fx '#define CONFIG_H264_VAAPI_HWACCEL 1' config_components.h
make -j"${FFMPEG_JOBS:-$(nproc)}" ffmpeg ffprobe
for tool in ffmpeg ffprobe; do
    header=$(LC_ALL=C "${compiler}readelf" -hW "$tool")
    segments=$(LC_ALL=C "${compiler}readelf" -lW "$tool")
    grep -Eq 'Machine:[[:space:]]+AArch64$' <<< "$header"
    grep -Eq '^[[:space:]]*INTERP[[:space:]]' <<< "$segments"
    versions=$(LC_ALL=C "${compiler}readelf" --version-info "$tool")
    if ! grep -oE 'GLIBC_[0-9]+(\.[0-9]+)+' <<< "$versions" | awk -F '[_.]' '
        $2 > 2 || ($2 == 2 && $3 > 36) {bad=1} END {exit bad}'; then
        echo "FFmpeg requires a newer glibc than fnOS: $tool" >&2
        exit 1
    fi
    install -m755 "$tool" "$work/result/$tool"
done
install -m644 COPYING.LGPLv2.1 "$work/result/COPYING.LGPLv2.1"
"$python" - "$work/result" "$tag" "$revision" "$archive_sha" "$patch_file" <<'PY'
import hashlib
import json
from pathlib import Path
import sys

root, tag, revision, archive_sha, patch = sys.argv[1:]
root = Path(root)

def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

manifest = {
    "version": tag,
    "ffmpeg_revision": revision,
    "source_archive_sha256": archive_sha,
    "venus_patch_sha256": sha256(Path(patch)),
    "vaapi": True,
    "linkage": "target-libva",
    "files": {name: sha256(root / name) for name in ("ffmpeg", "ffprobe", "COPYING.LGPLv2.1")},
}
(root / "ffmpeg-build.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
PY
mv -Tn -- "$work/result" "$output"
[[ ! -e $work/result ]]
