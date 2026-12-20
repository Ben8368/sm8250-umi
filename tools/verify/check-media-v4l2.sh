#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail

if (( EUID != 0 )); then
    echo 'Run as root on the installed Umi fnOS system.' >&2
    exit 1
fi
if ! grep -zFxq 'xiaomi,umi' /proc/device-tree/compatible &&
   ! grep -zFxq 'Qualcomm Technologies, Inc. xiaomi umi' /proc/device-tree/model; then
    echo 'This test requires an installed Xiaomi Umi.' >&2
    exit 1
fi
pid=$(systemctl show mediasrv.service --property=MainPID --value)
[[ $pid =~ ^[1-9][0-9]*$ && -r /proc/$pid/environ ]] || exit 1
media_env=()
while IFS= read -r -d '' entry; do
    case ${entry%%=*} in
        LD_PRELOAD|LD_LIBRARY_PATH) media_env+=("$entry") ;;
    esac
done < "/proc/$pid/environ"
work=$(mktemp -d /run/umi-media-v4l2-check.XXXXXXXX)
trap 'rm -f -- "$work/output.h264" "$work/encode.log" "$work/decode.log"; rmdir -- "$work"' EXIT
run=(nsenter --target "$pid" --mount -- env -u LD_PRELOAD -u LD_LIBRARY_PATH
     "${media_env[@]}" timeout 45 /usr/trim/lib/mediasrv/ffmpeg)
driver="driver '(qcom-venus|iris_driver)'"
if ! "${run[@]}" -y -hide_banner -nostdin -loglevel verbose \
    -f lavfi -i testsrc2=size=640x360:rate=24 -vf format=nv12 \
    -c:v h264_v4l2m2m -frames:v 16 -f h264 "$work/output.h264" > "$work/encode.log" 2>&1; then
    cat "$work/encode.log" >&2
    exit 1
fi
grep -Eq "$driver" "$work/encode.log" || { cat "$work/encode.log" >&2; exit 1; }
if ! "${run[@]}" -hide_banner -nostdin -loglevel verbose -xerror -progress pipe:1 \
    -c:v h264_v4l2m2m -f h264 -i "$work/output.h264" -f null - > "$work/decode.log" 2>&1; then
    cat "$work/decode.log" >&2
    exit 1
fi
grep -Eq "$driver" "$work/decode.log" || { cat "$work/decode.log" >&2; exit 1; }
frames=$(awk -F= '$1 == "frame" { n=$2 } END { print n }' "$work/decode.log")
[[ $frames == 16 ]] || { echo "Expected 16 decoded frames, got ${frames:-none}." >&2; exit 1; }
grep -E "$driver" "$work/encode.log" "$work/decode.log"
printf 'V4L2 H.264 hardware encode and decode verified, %s frames.\n' "$frames"
