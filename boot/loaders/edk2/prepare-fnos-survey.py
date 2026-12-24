#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare an intermediate fnOS boot input for the RAM-only survey experiment."""
import argparse
import gzip
from hashlib import sha256
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
NATIVE = runpy.run_path(str(HERE / 'fnos-efi-payload.py'))
PACK = runpy.run_path(str(NATIVE['PACKER']))
TOOLS = NATIVE['TOOLS']
ABL = TOOLS['ABL']
entries = runpy.run_path(str(ABL / 'rebuild-boot.py'))['iter_cpio']
entry = runpy.run_path(str(ABL / 'make-ram-probe.py'))['newc_entry']
ORDER = 'scripts/init-bottom/ORDER'
EXPECTED = b'/scripts/init-bottom/udev "$@"\n[ -e /conf/param.conf ] && . /conf/param.conf\n'
CALL = b'/umi-survey/busybox timeout 12 /umi-survey/busybox sh /umi-survey/probe || :\n'


def instrument(initrd, busybox):
    raw = gzip.decompress(initrd)
    files = list(entries(raw))
    if not files or files[-1].name != 'TRAILER!!!' or any(raw[sum(len(f.raw) for f in files):]):
        raise ValueError('expected one complete newc archive')
    paths = {f.name for f in files}
    if len(paths) != len(files) or any(p.split('/')[0] == 'umi-survey' for p in paths):
        raise ValueError('duplicate or existing survey entries')
    if not {ORDER, 'scripts/init-bottom/udev', 'usr/sbin/modprobe'} <= paths or not any(
            p.endswith('/kernel/net/qrtr/qrtr.ko') for p in paths):
        raise ValueError('expected native init-bottom and QRTR module')
    body = []
    for f in files[:-1]:
        if f.name != ORDER:
            body.append(f.raw)
            continue
        offset = (110 + len(ORDER) + 1 + 3) & ~3
        if f.mode != 0o100644 or f.raw[offset:offset+f.size] != EXPECTED:
            raise ValueError('unrecognized init-bottom ordering')
        body.append(entry(ORDER, 1, f.mode, CALL + EXPECTED))
    body.extend([entry('umi-survey', 2, 0o40700, b''),
                 entry('umi-survey/busybox', 3, 0o100700, busybox),
                 entry('umi-survey/probe', 4, 0o100600, (HERE / 'fnos-survey-probe.sh').read_bytes()),
                 files[-1].raw])
    return gzip.compress(b''.join(body), mtime=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('boot', type=Path)
    parser.add_argument('sha256')
    parser.add_argument('root_uuid')
    parser.add_argument('busybox_deb', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    _, initrd, cmdline = NATIVE['payload'](args.boot, args.sha256, args.root_uuid)
    data = args.boot.read_bytes()
    if sha256(data).hexdigest() != args.sha256:
        raise ValueError('native boot input changed')
    header, kernel, _, dtb = PACK['split_boot'](data)
    probe = instrument(initrd, TOOLS['pinned_busybox'](args.busybox_deb))
    result = PACK['pack_boot'](header, kernel, probe, dtb, cmdline.encode('ascii'))
    with args.output.open('xb') as stream:
        stream.write(result)
    print(sha256(result).hexdigest(), args.output)


if __name__ == '__main__':
    main()
