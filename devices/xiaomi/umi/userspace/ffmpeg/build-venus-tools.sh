#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Build independent tools, not libraries to load into fnOS mediasrv.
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
compiler=${CROSS_COMPILE:-aarch64-linux-gnu-}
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
# Keep the tools independent of both the host sysroot ABI and the donor's
# libavcodec; never substitute a .63 shared library for one of its SONAMEs.
./configure --arch=aarch64 --target-os=linux --enable-cross-compile --cross-prefix="$compiler" \
    --disable-autodetect --disable-doc --disable-debug --disable-network --disable-ffplay \
    --enable-v4l2-m2m --extra-ldflags=-static
grep -Fx '#define CONFIG_H264_V4L2M2M_ENCODER 1' config_components.h
make -j"${FFMPEG_JOBS:-$(nproc)}" ffmpeg ffprobe
for tool in ffmpeg ffprobe; do
    header=$(LC_ALL=C "${compiler}readelf" -hW "$tool")
    segments=$(LC_ALL=C "${compiler}readelf" -lW "$tool")
    grep -Eq 'Machine:[[:space:]]+AArch64$' <<< "$header"
    if grep -Eq '^[[:space:]]*(INTERP|DYNAMIC)[[:space:]]' <<< "$segments"; then
        echo "Expected static AArch64 ELF: $tool" >&2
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
    "files": {name: sha256(root / name) for name in ("ffmpeg", "ffprobe", "COPYING.LGPLv2.1")},
}
(root / "ffmpeg-venus.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
PY
mv -Tn -- "$work/result" "$output"
[[ ! -e $work/result ]]
