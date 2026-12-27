#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Write an Android sparse v1.0 image using explicit RAW chunks only."""

import argparse
import hashlib
from pathlib import Path
import struct

MAGIC = 0xED26FF3A
BLOCK_SIZE = 4096
FILE_HEADER = struct.Struct("<IHHHHIIII")
CHUNK_HEADER = struct.Struct("<HHII")
RAW_CHUNK = 0xCAC1
MAX_CHUNK_BYTES = 64 * 1024 * 1024
MAX_CHUNK_BLOCKS = MAX_CHUNK_BYTES // BLOCK_SIZE


def convert(raw_path: Path, sparse_path: Path) -> tuple[str, int, int]:
    raw_size = raw_path.stat().st_size
    if raw_size == 0 or raw_size % BLOCK_SIZE:
        raise ValueError(f"raw image size must be a non-zero multiple of {BLOCK_SIZE}")
    total_blocks = raw_size // BLOCK_SIZE
    if total_blocks > 0xFFFFFFFF:
        raise ValueError("raw image exceeds the Android sparse block-count limit")

    digest = hashlib.sha256()
    chunk_count = 0
    with raw_path.open("rb") as source, sparse_path.open("wb") as target:
        target.write(bytes(FILE_HEADER.size))
        while True:
            data = source.read(MAX_CHUNK_BYTES)
            if not data:
                break
            if len(data) % BLOCK_SIZE:
                raise ValueError("source ended with a partial sparse block")
            blocks = len(data) // BLOCK_SIZE
            if blocks > MAX_CHUNK_BLOCKS:
                raise ValueError("RAW chunk exceeds the 64 MiB fastboot limit")
            digest.update(data)
            target.write(CHUNK_HEADER.pack(RAW_CHUNK, 0, blocks, CHUNK_HEADER.size + len(data)))
            target.write(data)
            chunk_count += 1
            if chunk_count > 0xFFFFFFFF:
                raise ValueError("raw image exceeds the Android sparse chunk-count limit")

        target.seek(0)
        target.write(FILE_HEADER.pack(
            MAGIC, 1, 0, FILE_HEADER.size, CHUNK_HEADER.size,
            BLOCK_SIZE, total_blocks, chunk_count, 0,
        ))

    return digest.hexdigest(), total_blocks, chunk_count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("sparse", type=Path)
    args = parser.parse_args()
    try:
        raw_sha256, blocks, chunks = convert(args.raw, args.sparse)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"raw_sha256={raw_sha256} blocks={blocks} raw_chunks={chunks} dont_care_chunks=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
