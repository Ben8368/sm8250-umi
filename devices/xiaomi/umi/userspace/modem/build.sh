#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
out=${1:?new output directory}
mkdir -- "$out"
cc=${CROSS_COMPILE:-aarch64-linux-gnu-}gcc
common=(-O2 -static -Wall -Wextra -Wformat -Werror=format-security -fstack-protector-strong)
"$cc" "${common[@]}" -pthread -o "$out/mi10-mdm" \
    "$here/mi10-mdm.c" "$here/mi10-mdm-sahara.c"
"$cc" "${common[@]}" -o "$out/mi10-qmi" \
    "$here/mi10-qmi.c" "$here/mi10-qmi-transport.c" "$here/mi10-qmi-data.c"
"$cc" "${common[@]}" -I"$here/qrtr" -o "$out/tqftpserv" \
    "$here/tqftpserv/tqftpserv.c" "$here/tqftpserv/tftp-packet.c" \
    "$here/tqftpserv/tftp-request.c" "$here/tqftpserv/tftp-transfer.c" "$here/tqftpserv/translate.c" \
    "$here/qrtr/qrtr.c" "$here/qrtr/logging.c"
