#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
(( EUID == 0 )) || { echo 'Run as root on the installed Umi fnOS system.' >&2; exit 1; }
if ! grep -zFxq 'xiaomi,umi' /proc/device-tree/compatible &&
   ! grep -zFxq 'Qualcomm Technologies, Inc. xiaomi umi' /proc/device-tree/model; then
    echo 'This test requires an installed Xiaomi Umi.' >&2; exit 1;
fi
codec=${1:-h264}
[[ $codec == h264 || $codec == hevc ]] || { echo "Usage: $0 [h264|hevc]" >&2; exit 2; }
node=${UMI_VAAPI_DEVICE:-/dev/dri/renderD128}
[[ -c $node ]] || { echo "Missing render device: $node" >&2; exit 1; }
pid=$(systemctl show mediasrv.service --property=MainPID --value)
[[ $pid =~ ^[1-9][0-9]*$ && -r /proc/$pid/environ ]] || exit 1
media_env=()
while IFS= read -r -d '' entry; do
    case ${entry%%=*} in
        LD_PRELOAD|LD_LIBRARY_PATH) media_env+=("$entry") ;;
    esac
done < "/proc/$pid/environ"
work=$(mktemp -d /run/umi-vaapi-check.XXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
run=(nsenter --target "$pid" --mount -- env -u LD_PRELOAD -u LD_LIBRARY_PATH
     "${media_env[@]}" LIBVA_DRIVER_NAME=qcom timeout 60 /usr/trim/lib/mediasrv/ffmpeg)
run_test() {
    local log=$1
    shift
    if ! "${run[@]}" -hide_banner -nostdin -loglevel verbose -xerror "$@" > "$work/$log" 2>&1; then
        cat "$work/$log" >&2
        return 1
    fi
}
failed=0
if run_test encode.log -y -vaapi_device "$node" -f lavfi -i testsrc2=size=640x360:rate=24 \
    -vf format=nv12,hwupload -c:v "${codec}_vaapi" -bf 0 -frames:v 16 -f "$codec" "$work/output.$codec"; then
    echo "VA-API $codec hardware encoding passed."
else
    echo "VA-API $codec hardware encoding failed." >&2
    failed=1
fi
software=libx264
[[ $codec != hevc ]] || software=libx265
if run_test fixture.log -y -f lavfi -i testsrc2=size=640x360:rate=24 \
    -vf format=yuv420p -c:v "$software" -bf 0 -threads 2 -frames:v 16 -f "$codec" "$work/input.$codec"; then
    if run_test decode.log -hwaccel vaapi -hwaccel_device "$node" -hwaccel_output_format vaapi \
        -c:v "$codec" -f "$codec" -i "$work/input.$codec" -vf hwdownload,format=nv12 \
        -progress pipe:1 -f null -; then
        frames=$(awk -F= '$1 == "frame" { n=$2 } END { print n }' "$work/decode.log")
        if [[ $frames == 16 ]]; then
            echo "VA-API $codec hardware decoding passed, $frames frames."
        else
            echo "Unexpected decoded frame count: ${frames:-none}." >&2
            failed=1
        fi
    else
        echo "VA-API $codec hardware decoding failed." >&2
        failed=1
    fi
else
    echo "Could not create the $codec test stream with $software." >&2
    failed=1
fi
if run_test vpp.log -vaapi_device "$node" -f lavfi -i testsrc2=size=640x360:rate=24 \
    -vf format=nv12,hwupload,scale_vaapi=w=320:h=180,hwdownload,format=nv12 \
    -frames:v 16 -f null -; then
    echo 'VA-API scaling verified.'
else
    echo 'VA-API scaling failed or is unavailable.' >&2
    failed=1
fi
exit "$failed"
