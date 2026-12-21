# SPDX-License-Identifier: GPL-2.0-only
"""Read and verify the root archive of a fnOS ISO9660 image."""
import hashlib
import os
from pathlib import Path
import tempfile

SECTOR = 2048


def root_extent(stream, name, iso_size):
    """Locate a single-extent file in the ISO9660 primary root directory."""
    root = None
    for sector in range(16, 80):
        stream.seek(sector * SECTOR)
        descriptor = stream.read(SECTOR)
        if len(descriptor) != SECTOR or descriptor[1:6] != b"CD001":
            raise ValueError("Invalid ISO9660 volume descriptor")
        if descriptor[0] == 1:
            if int.from_bytes(descriptor[128:130], "little") != SECTOR:
                raise ValueError("Unsupported ISO9660 block size")
            root = descriptor[156:190]
            break
        if descriptor[0] == 255:
            break
    if root is None or root[0] < 34:
        raise ValueError("ISO9660 primary root directory not found")
    start = int.from_bytes(root[2:6], "little") * SECTOR
    size = int.from_bytes(root[10:14], "little")
    if not 0 < size <= 64 * 1024 * 1024 or start + size > iso_size:
        raise ValueError("Invalid ISO9660 root directory extent")
    stream.seek(start)
    directory = stream.read(size)
    matches = []
    offset = 0
    while offset < len(directory):
        length = directory[offset]
        if length == 0:
            offset = (offset // SECTOR + 1) * SECTOR
            continue
        record = directory[offset:offset + length]
        if (length < 34 or len(record) != length or offset % SECTOR + length > SECTOR
                or 33 + record[32] > length):
            raise ValueError("Invalid ISO9660 directory record")
        filename = record[33:33 + record[32]].split(b";", 1)[0]
        if filename.lower() == name.lower().encode("ascii"):
            if record[25] & (2 | 128):
                raise ValueError("Directory or multi-extent archive is unsupported")
            position = int.from_bytes(record[2:6], "little") * SECTOR
            length_bytes = int.from_bytes(record[10:14], "little")
            if position + length_bytes > iso_size:
                raise ValueError("Archive extent exceeds ISO size")
            matches.append((position, length_bytes))
        offset += length
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one root file named {name}")
    return matches[0]


def extract_archive(iso, archive, expected_size=None, expected_sha=None):
    with iso.open("rb") as source:
        return extract_archive_stream(source, archive, os.fstat(source.fileno()).st_size,
                                      expected_size, expected_sha)


def extract_archive_stream(source, archive, iso_size, expected_size=None, expected_sha=None):
    position, size = root_extent(source, "trimfs.tgz", iso_size)
    if expected_size is not None and size != expected_size:
        raise ValueError("ISO archive size differs from the lock")
    source.seek(position)
    # Copy exactly the extent without reading the next ISO block.
    with tempfile.NamedTemporaryFile(dir=archive.parent, delete=False) as temp:
        temporary = Path(temp.name)
    try:
        with temporary.open("wb") as target:
            remaining = size
            hashed = hashlib.sha256()
            while remaining:
                data = source.read(min(1024 * 1024, remaining))
                if not data:
                    raise ValueError("Truncated ISO archive extent")
                target.write(data)
                hashed.update(data)
                remaining -= len(data)
        digest = hashed.hexdigest()
        if expected_sha is not None and digest != expected_sha:
            raise ValueError("Extracted archive SHA-256 differs from the lock")
        temporary.replace(archive)
    finally:
        temporary.unlink(missing_ok=True)
    return size, digest
