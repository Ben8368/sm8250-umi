#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read Btrfs extent metadata for a regular file using TREE_SEARCH."""
import argparse
import fcntl
import os
import struct

KEY = struct.Struct('<7Q4I4Q')
HEADER = struct.Struct('<QQQII')
TREE_SEARCH = 0xD0009411  # _IOWR(0x94, 17, 4096)
EXTENT_DATA = 108
MAX = (1 << 64) - 1


def inspect(fd):
    size = os.fstat(fd).st_size
    inode = os.fstat(fd).st_ino
    offset = 0
    extents = []
    while offset < size:
        buf = bytearray(4096)
        KEY.pack_into(buf, 0, 0, inode, inode, offset, MAX, 0, MAX,
                      EXTENT_DATA, EXTENT_DATA, 1024, 0, 0, 0, 0, 0)
        fcntl.ioctl(fd, TREE_SEARCH, buf, True)
        count = KEY.unpack_from(buf)[9]
        if not count:
            break
        pos = KEY.size
        for _ in range(count):
            _, obj, start, kind, length = HEADER.unpack_from(buf, pos)
            pos += HEADER.size
            if obj != inode or kind != EXTENT_DATA or length < 21 or pos + length > len(buf):
                raise ValueError('invalid extent search result')
            compression, extent_type = buf[pos + 16], buf[pos + 20]
            if extent_type != 1 or length < 53:
                raise ValueError('expected regular file extents')
            span, = struct.unpack_from('<Q', buf, pos + 45)
            extents.append((start, span, compression))
            pos += length
            offset = start + span
        if not span:
            raise ValueError('zero-length extent')
    return size, extents


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file')
    parser.add_argument('--require-zstd', action='store_true')
    args = parser.parse_args()
    with open(args.file, 'rb') as f:
        size, extents = inspect(f.fileno())
    covered = 0
    for start, span, compression in extents:
        if start != covered or not span:
            raise ValueError('extent gap or overlap')
        covered = start + span
    if not size or covered < size:
        raise ValueError('incomplete extent coverage')
    counts = {c: sum(e[2] == c for e in extents) for c in sorted({e[2] for e in extents})}
    print(f'bytes={size} extents={len(extents)} compression={counts} (3=zstd)')
    if args.require_zstd and set(counts) != {3}:
        raise SystemExit('not all extents are zstd')


if __name__ == '__main__':
    main()
