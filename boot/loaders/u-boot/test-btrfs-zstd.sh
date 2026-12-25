#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run with a sandbox U-Boot built from the locked source and a new output path.
set -euo pipefail
if [[ $# != 3 ]]; then
    echo "usage: $0 /absolute/path/to/u-boot /absolute/path/to/u-boot.dtb NEW_OUTPUT_DIR" >&2
    exit 2
fi
uboot=$(realpath "$1")
dtb=$(realpath "$2")
mkdir "$3"
out=$(realpath "$3")
[[ $out != *[[:space:]]* ]] || { echo "output path must not contain whitespace" >&2; exit 2; }
cd "$out"
mkdir mnt
truncate -s 256M fixture.img
mkfs.btrfs -q -s 4096 fixture.img
mount -o loop,compress-force=zstd:1 fixture.img mnt
trap 'umount "$out/mnt" 2>/dev/null || true' EXIT
python3 - <<'PY'
from pathlib import Path
import random
r = random.Random(8250)
data = b''.join(bytes([i % 251]) * 2048 + r.randbytes(2048) for i in range(1024))
Path('mnt/probe.bin').write_bytes(data)
PY
sync
umount mnt
trap - EXIT
btrfs inspect-internal dump-tree -t 5 fixture.img >tree.log
grep -m 1 'compression 3 (zstd)' tree.log
"$uboot" -d "$dtb" -c "host bind 0 $out/fixture.img; fstype host 0:0; load host 0:0 1000000 /probe.bin; crc32 1000000 \${filesize}; poweroff" >run.log 2>&1
python3 - <<'PY'
import random, re, zlib
r = random.Random(8250)
data = b''.join(bytes([i % 251]) * 2048 + r.randbytes(2048) for i in range(1024))
expected = f'{zlib.crc32(data):08x}'
log = open('run.log').read()
assert '4194304 bytes read' in log, 'incomplete read'
assert re.search(r'==>\s*' + expected, log), f'CRC32 mismatch: expected {expected}'
print('Compressed Btrfs read CRC32 PASS', expected)
PY
