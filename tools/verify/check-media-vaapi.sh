#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
(( EUID == 0 )) || { echo 'Run as root on Umi fnOS.' >&2; exit 2; }
if ! grep -zFxq 'xiaomi,umi' /proc/device-tree/compatible &&
   ! grep -zFxq 'Qualcomm Technologies, Inc. xiaomi umi' /proc/device-tree/model; then
    echo 'This test requires an installed Xiaomi Umi.' >&2; exit 2
fi
codec=${1:-h264}
[[ $codec == h264 || $codec == hevc ]] || { echo "Usage: $0 [h264|hevc]" >&2; exit 2; }
bframes=${UMI_VAAPI_BFRAMES:-0}
[[ $bframes == 0 || $bframes == 2 ]] || { echo 'UMI_VAAPI_BFRAMES must be 0 or 2.' >&2; exit 2; }
node=${UMI_VAAPI_DEVICE:-/dev/dri/renderD128}
ffmpeg=/usr/local/libexec/umi-ffmpeg/ffmpeg
[[ -c $node && -x $ffmpeg ]] || { echo 'Missing render device or integrated FFmpeg.' >&2; exit 2; }
work=$(mktemp -d /run/umi-vaapi-check.XXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
run=(env -u LD_PRELOAD -u LD_LIBRARY_PATH LIBVA_DRIVER_NAME=qcom timeout 60 "$ffmpeg")
run_test() {
    local log=$1
    shift
    if ! "${run[@]}" -hide_banner -nostdin -loglevel warning -xerror "$@" > "$work/$log" 2>&1; then
        cat "$work/$log" >&2
        return 1
    fi
}
# The vendor binary supplies software test streams when libx264/libx265 are
# unavailable in the standalone build. Hardware tests always use the pinned tool.
pid=$(systemctl show mediasrv.service --property=MainPID --value)
[[ $pid =~ ^[1-9][0-9]*$ && -r /proc/$pid/environ ]] || exit 2
media_env=()
while IFS= read -r -d '' entry; do
    case ${entry%%=*} in LD_PRELOAD|LD_LIBRARY_PATH) media_env+=("$entry");; esac
done < "/proc/$pid/environ"
fixture=(nsenter --target "$pid" --mount -- env -u LD_PRELOAD -u LD_LIBRARY_PATH
         "${media_env[@]}" timeout 60 /usr/trim/lib/mediasrv/ffmpeg)
software=libx264
[[ $codec != hevc ]] || software=libx265
if ! "${fixture[@]}" -hide_banner -nostdin -loglevel warning -xerror -y \\
    -f lavfi -i testsrc2=size=640x360:rate=24 -vf format=yuv420p \\
    -c:v "$software" -bf "$bframes" -threads 2 -frames:v 16 -f "$codec" "$work/input.$codec" \\
    > "$work/fixture.log" 2>&1; then
    cat "$work/fixture.log" >&2
    echo 'Software fixture generation failed.' >&2
    exit 1
fi
failed=0
if run_test reference.log -threads 1 -f "$codec" -i "$work/input.$codec" \\
    -vf format=yuv420p -f framemd5 -y "$work/reference.md5" &&
   run_test decode.log -threads 1 -hwaccel vaapi -hwaccel_device "$node" \\
    -hwaccel_output_format vaapi -f "$codec" -i "$work/input.$codec" \\
    -vf hwdownload,format=nv12,format=yuv420p -f framemd5 -y "$work/decode.md5"; then
    for name in reference decode; do
        awk -F, '!/^#/ && NF >= 6 {gsub(/[[:space:]]/, "", $NF); print $NF}' \\
            "$work/$name.md5" > "$work/$name.hash"
    done
    if [[ $(wc -l < "$work/reference.hash") == 16 ]] && cmp -s "$work/reference.hash" "$work/decode.hash"; then
        echo "VA-API $codec decode verified: 16 matching frames, B-frames=$bframes."
    else
        echo 'Decoded frame hashes differ or frame count is incomplete.' >&2
        failed=1
    fi
else
    echo "VA-API $codec decode failed." >&2
    failed=1
fi
if run_test encode.log -y -vaapi_device "$node" -f lavfi -i testsrc2=size=640x360:rate=24 \\
    -vf format=nv12,hwupload -c:v "${codec}_vaapi" -bf 0 -frames:v 16 -f "$codec" "$work/output.$codec"; then
    echo "VA-API $codec encode passed."
else
    echo "VA-API $codec encode unavailable or failed." >&2
    failed=1
fi
if run_test vpp.log -vaapi_device "$node" -f lavfi -i testsrc2=size=640x360:rate=24 \\
    -vf format=nv12,hwupload,scale_vaapi=w=320:h=180,hwdownload,format=nv12 \\
    -frames:v 16 -f null -; then
    echo 'VA-API scaling passed.'
else
    echo 'VA-API scaling unavailable or failed.' >&2
    failed=1
fi
exit "$failed"
