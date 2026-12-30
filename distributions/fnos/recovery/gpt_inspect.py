#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Inspect both GPT copies through a read-only stream. Never write a device."""
import argparse
import json
import os
from pathlib import Path
import stat
import struct
from uuid import UUID
import zlib

from recovery_layout import SECTOR_BYTES, plan_first_install, plan_layout

HEADER = struct.Struct("<8sIIIIQQQQ16sQIII")
MAX_TABLE_BYTES = 16 << 20


def read_at(stream, offset, length, disk_bytes):
    if offset < 0 or length < 0 or offset + length > disk_bytes:
        raise ValueError("GPT read outside disk")
    stream.seek(offset)
    data = stream.read(length)
    if len(data) != length:
        raise ValueError("Short GPT read")
    return bytes(data)


def read_header(stream, lba, disk_bytes, sector):
    data = read_at(stream, lba * sector, sector, disk_bytes)
    (magic, revision, size, checksum, reserved, current, alternate, first, last,
     disk_id, table_lba, count, entry_size, table_crc) = HEADER.unpack_from(data)
    if (magic != b"EFI PART" or revision != 0x10000 or reserved or current != lba
            or not HEADER.size <= size <= sector or not UUID(bytes_le=disk_id).int):
        raise ValueError("Invalid GPT header")
    checked = bytearray(data[:size])
    checked[16:20] = b"\0" * 4
    if zlib.crc32(checked) != checksum:
        raise ValueError("GPT header CRC mismatch")
    if (not count or entry_size < 128 or entry_size % 8
            or count * entry_size > MAX_TABLE_BYTES):
        raise ValueError("Invalid GPT entry array size")
    table_bytes = count * entry_size
    entries = read_at(stream, table_lba * sector, table_bytes, disk_bytes)
    if zlib.crc32(entries) != table_crc:
        raise ValueError("GPT entry array CRC mismatch")
    return (alternate, first, last, disk_id, table_lba, count, entry_size, entries)


def inspect(stream, disk_bytes, sector=SECTOR_BYTES, device="disk", *, first_install=False):
    """Return the validated logical plan and GPT identity for the reference layout."""
    if sector != SECTOR_BYTES or disk_bytes % sector or disk_bytes < 4 * sector:
        raise ValueError("Expected a whole 4 KiB-sector disk")
    end = disk_bytes // sector - 1
    mbr = read_at(stream, 0, 512, disk_bytes)
    records = [mbr[446 + i * 16:462 + i * 16] for i in range(4)]
    used = [record for record in records if record[4]]
    if (mbr[510:512] != b"\x55\xaa" or len(used) != 1 or used[0][4] != 0xee
            or struct.unpack_from("<II", used[0], 8) != (1, min(end, 0xffffffff))):
        raise ValueError("Invalid or hybrid protective MBR")
    primary = read_header(stream, 1, disk_bytes, sector)
    backup = read_header(stream, end, disk_bytes, sector)
    alt, first, last, disk_id, table, count, size, entries = primary
    b_alt, b_first, b_last, b_id, b_table, b_count, b_size, b_entries = backup
    table_sectors = (count * size + sector - 1) // sector
    if (alt != end or b_alt != 1 or (first, last, disk_id, count, size, entries) !=
            (b_first, b_last, b_id, b_count, b_size, b_entries)
            or not 2 <= table < table + table_sectors <= first <= last < b_table
            or b_table + table_sectors > end):
        raise ValueError("GPT copies disagree or overlap usable space")
    partitions = []
    for index in range(count):
        entry = entries[index * size:(index + 1) * size]
        if entry[:16] == bytes(16):
            continue
        type_id, part_id = UUID(bytes_le=entry[:16]), UUID(bytes_le=entry[16:32])
        start, stop = struct.unpack_from("<QQ", entry, 32)
        if not part_id.int or stop < start:
            raise ValueError("Invalid GPT partition")
        try:
            name = entry[56:128].decode("utf-16-le").split("\0", 1)[0]
        except UnicodeDecodeError as error:
            raise ValueError("Invalid GPT partition name") from error
        suffix = "p" if device[-1:].isdigit() else ""
        partitions.append({"node": f"{device}{suffix}{index + 1}", "name": name,
                           "type": str(type_id), "uuid": str(part_id),
                           "start": start, "size": stop - start + 1})
    document = {"partitiontable": {"label": "gpt", "unit": "sectors",
                                  "sectorsize": sector, "firstlba": first,
                                  "lastlba": last, "partitions": partitions}}
    layout = (plan_first_install(document, disk_bytes, device) if first_install
              else plan_layout(document))
    return {"disk_guid": str(UUID(bytes_le=disk_id)), "disk_bytes": disk_bytes, "layout": layout}


def geometry(stream):
    info = os.fstat(stream.fileno())
    if stat.S_ISREG(info.st_mode):
        return info.st_size, SECTOR_BYTES
    if not stat.S_ISBLK(info.st_mode):
        raise ValueError("Expected a regular disk image or Linux block device")
    import fcntl
    sector = struct.unpack("=I", fcntl.ioctl(stream.fileno(), 0x1268, bytes(4)))[0]
    length = struct.unpack("=Q", fcntl.ioctl(stream.fileno(), 0x80081272, bytes(8)))[0]
    return length, sector


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("disk", type=Path, help="whole disk image or Linux block device")
    parser.add_argument("--first-install", action="store_true",
                        help="preview splitting unmodified Android userdata on the reference Umi")
    args = parser.parse_args()
    try:
        with args.disk.open("rb", buffering=0) as stream:
            length, sector = geometry(stream)
            result = inspect(stream, length, sector, str(args.disk), first_install=args.first_install)
    except (OSError, ValueError, struct.error) as error:
        parser.exit(1, f"GPT inspection failed: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
