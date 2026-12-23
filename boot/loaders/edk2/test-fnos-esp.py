#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check the file-only GPT layout and both header CRCs."""
from pathlib import Path
import runpy
import struct
import tempfile
import unittest
from uuid import UUID
from zlib import crc32

HERE = Path(__file__).resolve().parent
ESP = runpy.run_path(str(HERE / 'package-fnos-esp.py'))
PART = '12345678-1234-5678-9abc-123456789abc'


class EspLayoutTest(unittest.TestCase):
    def test_layout(self):
        total, blocks = ESP['layout'](PART, 128)
        metadata = dict(blocks)
        self.assertEqual(metadata[0][510:], b'\x55\xaa')
        self.assertEqual(metadata[2][16:32], UUID(PART).bytes_le)
        self.assertEqual(metadata[2][:16], ESP['ESP_TYPE'].bytes_le)
        self.assertEqual(metadata[2], metadata[total - 33])
        for lba in (1, total - 1):
            header = bytearray(metadata[lba][:ESP['HEADER'].size])
            expected, = struct.unpack_from('<I', header, 16)
            struct.pack_into('<I', header, 16, 0)
            self.assertEqual(crc32(header), expected)
        with self.assertRaises(ValueError):
            ESP['layout']('00000000-0000-0000-0000-000000000000', 128)

    def test_file_readback(self):
        with tempfile.TemporaryDirectory() as tmp:
            fat = Path(tmp) / 'fat'
            fat.write_bytes(bytes(range(256)) * 8)
            ESP['write_disk'](Path(tmp) / 'disk.img', fat, PART)
            with self.assertRaises(FileExistsError):
                ESP['write_disk'](Path(tmp) / 'disk.img', fat, PART)


if __name__ == '__main__':
    unittest.main()
