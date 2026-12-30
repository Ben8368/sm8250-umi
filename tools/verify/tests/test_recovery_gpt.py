# SPDX-License-Identifier: GPL-2.0-only
import io
from pathlib import Path
import struct
import sys
import unittest
from uuid import UUID
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "distributions/fnos/recovery"))
from gpt_inspect import HEADER, inspect
from recovery_layout import REFERENCE_UFS_BYTES, SECTOR_BYTES, SYSTEM_BYTES, SYSTEM_START

SECTOR = SECTOR_BYTES
TYPE = UUID("00000000-0000-0000-0000-000000000001").bytes_le
DISK = UUID("00000000-0000-0000-0000-000000000099").bytes_le


def header(current, alternate, last, table_lba, entries):
    data = bytearray(SECTOR)
    HEADER.pack_into(data, 0, b"EFI PART", 0x10000, HEADER.size, 0, 0, current,
                     alternate, 6, last, DISK, table_lba, 128, 128, zlib.crc32(entries))
    struct.pack_into("<I", data, 16, zlib.crc32(data[:HEADER.size]))
    return data


class SparseDisk(io.RawIOBase):
    """Represent a large disk without allocating the system partition."""
    def __init__(self, first_install=False):
        self.end = (REFERENCE_UFS_BYTES // SECTOR - 1 if first_install
                    else SYSTEM_START + SYSTEM_BYTES // SECTOR + 200)
        self.pos = 0
        entries = bytearray(128 * 128)
        parts = [(0, "vendor", 6, 99)]
        if first_install:
            parts.append((33, "userdata", SYSTEM_START, self.end - 4 - SYSTEM_START))
        else:
            parts.extend(((1, "userdata", SYSTEM_START, SYSTEM_BYTES // SECTOR),
                          (2, "primary", SYSTEM_START + SYSTEM_BYTES // SECTOR, 100)))
        for index, name, start, length in parts:
            offset = index * 128
            entries[offset:offset + 16] = TYPE
            entries[offset + 16:offset + 32] = UUID(int=index + 1).bytes_le
            struct.pack_into("<QQ", entries, offset + 32, start, start + length - 1)
            encoded = name.encode("utf-16-le")
            entries[offset + 56:offset + 56 + len(encoded)] = encoded
        mbr = bytearray(512)
        mbr[450] = 0xee
        struct.pack_into("<II", mbr, 454, 1, self.end)
        mbr[510:512] = b"\x55\xaa"
        self.data = {0: mbr, SECTOR: header(1, self.end, self.end - 5, 2, entries),
                     2 * SECTOR: bytearray(entries),
                     (self.end - 4) * SECTOR: bytearray(entries),
                     self.end * SECTOR: header(self.end, 1, self.end - 5, self.end - 4, entries)}

    @property
    def length(self):
        return (self.end + 1) * SECTOR

    def seek(self, offset, whence=0):
        if whence != 0:
            raise ValueError("Only absolute seeks are supported")
        self.pos = offset
        return offset

    def read(self, size=-1):
        result = self.data.get(self.pos, b"")[:size]
        self.pos += len(result)
        return result


class GptInspectionTests(unittest.TestCase):
    def test_reference_layout(self):
        disk = SparseDisk()
        result = inspect(disk, disk.length, device="/dev/sda")
        self.assertEqual(result["layout"]["system"]["node"], "/dev/sda2")
        self.assertEqual(result["layout"]["system"]["bytes"], SYSTEM_BYTES)
        self.assertEqual(result["layout"]["protected_partitions"], 2)

    def test_first_install_is_read_only_and_uses_only_stock_tail(self):
        disk = SparseDisk(first_install=True)
        before = {key: bytes(data) for key, data in disk.data.items()}
        result = inspect(disk, disk.length, device="/dev/sda", first_install=True)["layout"]
        self.assertEqual(result["mode"], "first-install-plan-only")
        self.assertEqual(result["system"]["node"], "/dev/sda34")
        self.assertTrue(result["android_userdata_replaced"])
        self.assertEqual(result["unallocated_tail"]["bytes"] + SYSTEM_BYTES,
                         result["system"]["old_sectors"] * SECTOR)
        self.assertEqual(disk.data, before)
        with self.assertRaisesRegex(ValueError, "initialize layout separately"):
            inspect(disk, disk.length)
        prepared = SparseDisk()
        with self.assertRaisesRegex(ValueError, "stock 256 GB"):
            inspect(prepared, prepared.length, first_install=True)

    def test_reject_corrupt_copies(self):
        for location, offset in ((0, 510), (SECTOR, 16), (2 * SECTOR, 40),
                                 ("backup_table", 40), ("backup_header", 16)):
            with self.subTest(location=location):
                disk = SparseDisk()
                if location == "backup_table":
                    location = (disk.end - 4) * SECTOR
                elif location == "backup_header":
                    location = disk.end * SECTOR
                disk.data[location][offset] ^= 1
                with self.assertRaises(ValueError):
                    inspect(disk, disk.length)

    def test_reject_wrong_sector_and_mismatched_valid_copies(self):
        disk = SparseDisk()
        with self.assertRaises(ValueError):
            inspect(disk, disk.length, sector=512)
        entries = disk.data[(disk.end - 4) * SECTOR]
        entries[56] ^= 1
        disk.data[disk.end * SECTOR] = header(disk.end, 1, disk.end - 5, disk.end - 4, entries)
        with self.assertRaisesRegex(ValueError, "disagree"):
            inspect(disk, disk.length)

    def test_reject_valid_but_overlapping_partitions(self):
        disk = SparseDisk()
        entries = disk.data[2 * SECTOR]
        struct.pack_into("<Q", entries, 40, SYSTEM_START)
        disk.data[(disk.end - 4) * SECTOR] = bytearray(entries)
        disk.data[SECTOR] = header(1, disk.end, disk.end - 5, 2, entries)
        disk.data[disk.end * SECTOR] = header(disk.end, 1, disk.end - 5, disk.end - 4, entries)
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            inspect(disk, disk.length)
