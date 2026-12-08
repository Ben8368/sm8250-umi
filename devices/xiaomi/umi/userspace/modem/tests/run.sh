#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
modem=$(dirname -- "$here")
mode=${1:-host}
case "$mode" in host|sanitize|arm64) ;; *) echo "Usage: $0 [host|sanitize|arm64]" >&2; exit 2 ;; esac
if [[ $(uname -s) != Linux ]]; then
    echo 'SKIP modem tests require Linux (QRTR headers and openat2).'
    exit 0
fi
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT

if [[ $mode == arm64 ]]; then
    bash "$modem/build.sh" "$scratch/out" 2>"$scratch/compiler.log" || {
        cat "$scratch/compiler.log" >&2
        exit 1
    }
    cat "$scratch/compiler.log" >&2
    for prog in mi10-mdm mi10-qmi tqftpserv; do
        LC_ALL=C readelf -h "$scratch/out/$prog" > "$scratch/elf"
        grep -Eq 'Machine:[[:space:]]+AArch64$' "$scratch/elf"
        LC_ALL=C readelf -l "$scratch/out/$prog" > "$scratch/elf"
        if grep -q INTERP "$scratch/elf"; then
            echo "$prog has an unexpected interpreter" >&2
            exit 1
        fi
    done
    (cd "$scratch/out" && sha256sum mi10-mdm mi10-qmi tqftpserv)
    cli() {
        local expected=$1 message=$2 prog=$3 code=0
        shift 3
        (cd "$scratch/out" && timeout 10s qemu-aarch64 "./$prog" "$@") >"$scratch/stdout" 2>"$scratch/stderr" || code=$?
        if [[ $code != "$expected" || -s $scratch/stdout ]] || ! grep -Fq "$message" "$scratch/stderr"; then
            cat "$scratch/stdout" "$scratch/stderr" >&2
            echo "Unexpected CLI result for $prog (exit $code, expected $expected)" >&2
            exit 1
        fi
        printf 'PASS arm64 CLI %s %s\n' "$prog" "$*"
    }
    # These argument paths exit before opening any device or service socket.
    cli 2 'usage:' mi10-mdm -Z
    cli 2 'usage:' mi10-qmi
    cli 2 'usage:' mi10-qmi dtr
    cli 0 'Usage:' tqftpserv -h
    cli 1 'Usage:' tqftpserv unexpected
    exit 0
fi

# Keep libc calls at their public symbols so the test linker wrappers intercept them.
common=(-U_FORTIFY_SOURCE -std=gnu11 -Wall -Wextra -Werror -Wformat=2 -I"$modem")
if [[ $mode == sanitize ]]; then
    # Non-PIE avoids ASan shadow-map collisions with Linux address randomization.
    common+=(-O1 -g -fno-omit-frame-pointer -fno-pie -no-pie -fsanitize=address,undefined -fno-sanitize-recover=all)
    export ASAN_OPTIONS=detect_leaks=1:halt_on_error=1
else
    common+=(-O2)
fi

build_and_run() {
    local name=$1
    shift
    mkdir -- "$scratch/$name"
    "${CC:-cc}" "${common[@]}" "$here/$name.c" "$@" -o "$scratch/$name/test"
    (cd -- "$scratch/$name" && timeout 10s ./test)
}

build_and_run sahara "$modem/mi10-mdm-sahara.c" \
    -Wl,--wrap=poll,--wrap=read,--wrap=write
build_and_run qmi "$modem/mi10-qmi-transport.c" "$modem/mi10-qmi-data.c" \
    -Wl,--wrap=clock_gettime,--wrap=poll,--wrap=sendto,--wrap=recvfrom,--wrap=find_service \
    -Wl,--wrap=open,--wrap=openlog,--wrap=syslog
# Keep the existing signedness diagnostics visible in the TFTP sources.
build_and_run tftp -Wno-error=sign-compare -I"$modem/qrtr" -I"$modem/tqftpserv" \
    "$modem/tqftpserv/"{tftp-packet,tftp-request,tftp-transfer,translate}.c \
    -Wl,--wrap=connect,--wrap=recvfrom,--wrap=open
