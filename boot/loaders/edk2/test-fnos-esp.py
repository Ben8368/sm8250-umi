#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check GPT geometry, FAT32 geometry and native payload readback at both sector sizes."""
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import tempfile
import unittest
from uuid import UUID
from zlib import crc32

HERE = Path(__file__).resolve().parent
ESP = runpy.run_path(str(HERE / 'package-fnos-esp.py'))
PART = '12345678-1234-5678-9abc-123456789abc'
PACK = runpy.run_path(str(HERE / 'package-linux-efi.py'))


class EspLayoutTest(unittest.TestCase):
    def test_fat_mirrors(self):
        # Isolate the metadata gate before the external payload checker.
        for sector in (512, 4096):
            with self.subTest(sector=sector), tempfile.TemporaryDirectory() as tmp:
                fat = Path(tmp) / 'esp.fat'
                sectors = ESP['esp_size'](sector) // sector
                reserved = 32
                length = (sectors * 4 + sector - 1) // sector
                boot = bytearray(sector)
                struct.pack_into('<HBHB', boot, 11, sector, 1, reserved, 2)
                struct.pack_into('<III', boot, 28, 1024**2 // sector, sectors, length)
                struct.pack_into('<H', boot, 50, 6)
                end = (reserved + 2 * length) * sector
                with fat.open('wb') as stream:
                    stream.write(boot)
                    stream.seek(6 * sector)
                    stream.write(boot)
                    stream.truncate(end)
                calls = []
                pack = {'verify_fat': lambda path, files, expected_size: calls.append(path)}
                ESP['verify_esp'](fat, {}, sector, pack)
                for offset in (reserved * sector, end - 1):
                    with fat.open('r+b') as stream:
                        stream.seek(offset)
                        stream.write(b'\x01')
                    with self.assertRaisesRegex(ValueError, 'allocation table'):
                        ESP['verify_esp'](fat, {}, sector, pack)
                    with fat.open('r+b') as stream:
                        stream.seek(offset)
                        stream.write(b'\x00')
                with fat.open('r+b') as stream:
                    stream.truncate(end - 1)
                with self.assertRaisesRegex(ValueError, 'truncated'):
                    ESP['verify_esp'](fat, {}, sector, pack)
                for table_size, flags in ((1, 0), (length, 0x80)):
                    with fat.open('r+b') as stream:
                        stream.seek(36)
                        stream.write(struct.pack('<IH', table_size, flags))
                    with self.assertRaisesRegex(ValueError, 'geometry'):
                        ESP['verify_esp'](fat, {}, sector, pack)
                self.assertEqual(calls, [fat])

    @unittest.skipUnless(all(shutil.which(tool) for tool in ('mkfs.fat', 'fsck.fat', 'mmd', 'mdir', 'mattrib')),
                         'requires dosfstools and mtools')
    def test_empty_wrapper_rejects_hidden_fallback_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            fat = Path(tmp) / 'ram.fat'
            PACK['make_fat'](fat, {})
            PACK['verify_fat'](fat, {})
            subprocess.run(['mmd', '-i', fat, '::/EFI'], check=True)
            subprocess.run(['mattrib', '-i', fat, '+h', '::/EFI'], check=True)
            with self.assertRaisesRegex(ValueError, 'unexpected files'):
                PACK['verify_fat'](fat, {})

    def test_layout(self):
        for sector, first, start, tail in ((512, 34, 2048, 33), (4096, 6, 256, 5)):
            with self.subTest(sector=sector):
                total, blocks = ESP['layout'](PART, 128, sector)
                self.assertEqual(total, start + 128 + tail)
                metadata = dict(blocks)
                mbr = metadata[0]
                self.assertEqual(len(mbr), sector)
                self.assertEqual(mbr[450], 0xee)
                self.assertEqual(struct.unpack_from('<II', mbr, 454), (1, total - 1))
                self.assertEqual(mbr[510:512], b'\x55\xaa')
                self.assertEqual(mbr[512:], bytes(sector - 512))
                entries = metadata[2]
                self.assertEqual(entries, metadata[total - tail])
                self.assertEqual(entries[:16], ESP['ESP_TYPE'].bytes_le)
                self.assertEqual(entries[16:32], UUID(PART).bytes_le)
                self.assertEqual(struct.unpack_from('<QQ', entries, 32), (start, start + 127))
                for lba, other, table in ((1, total - 1, 2), (total - 1, 1, total - tail)):
                    block = metadata[lba]
                    self.assertEqual(len(block), sector)
                    self.assertEqual(block[92:], bytes(sector - 92))
                    header = bytearray(block[:92])
                    self.assertEqual(header[:8], b'EFI PART')
                    self.assertEqual(struct.unpack_from('<QQQQ', header, 24), (lba, other, first, start + 127))
                    self.assertEqual(struct.unpack_from('<QIII', header, 72), (table, 128, 128, crc32(entries)))
                    expected, = struct.unpack_from('<I', header, 16)
                    struct.pack_into('<I', header, 16, 0)
                    self.assertEqual(crc32(header), expected)
        with self.assertRaises(ValueError):
            ESP['layout']('00000000-0000-0000-0000-000000000000', 128)
        with self.assertRaises(ValueError):
            ESP['layout'](PART, 128, 1024)

    def test_file_readback(self):
        with tempfile.TemporaryDirectory() as tmp:
            fat = Path(tmp) / 'fat'
            fat.write_bytes(bytes(range(256)) * 8)
            ESP['write_disk'](Path(tmp) / 'disk.img', fat, PART)
            with self.assertRaises(FileExistsError):
                ESP['write_disk'](Path(tmp) / 'disk.img', fat, PART)
            with self.assertRaisesRegex(ValueError, 'aligned'):
                ESP['write_disk'](Path(tmp) / 'misaligned.img', fat, PART, 4096)

    def test_damaged_table_and_headers(self):
        with tempfile.TemporaryDirectory() as tmp:
            fat, disk = Path(tmp) / 'esp', Path(tmp) / 'disk'
            fat.write_bytes(b'F' * 4096)
            ESP['write_disk'](disk, fat, PART, 4096)
            for lba in (0, 1, 2, 257, 261):
                with self.subTest(lba=lba), disk.open('r+b') as stream:
                    stream.seek(lba * 4096 + 16)
                    saved = stream.read(1)
                    stream.seek(-1, 1)
                    stream.write(bytes([saved[0] ^ 1]))
                    stream.flush()
                    with self.assertRaisesRegex(ValueError, 'metadata'):
                        list(ESP['read_esp'](disk, PART, 4096, 4096))
                    stream.seek(-1, 1)
                    stream.write(saved)
            with self.assertRaisesRegex(ValueError, 'disk size'):
                list(ESP['read_esp'](disk, PART, 512, 4096))

    @unittest.skipUnless(all(shutil.which(tool) for tool in ('mkfs.fat', 'fsck.fat', 'mcopy', 'mdir', 'mtype')),
                         'requires dosfstools and mtools')
    def test_fat32_in_disk(self):
        files = {'LINUX.EFI': bytes(range(256)) * 27, 'INITRD.GZ': b'initrd' * 1234}
        for sector, mib in ((512, 80), (4096, 260)):
            with self.subTest(sector=sector), tempfile.TemporaryDirectory() as tmp:
                fat, disk = Path(tmp) / 'esp', Path(tmp) / 'disk'
                ESP['stage_esp'](fat, files, sector)
                ESP['write_disk'](disk, fat, PART, sector)
                fat.unlink()
                ESP['verify_image'](disk, fat, PART, sector, files, PACK)
                with disk.open('rb') as stream:
                    stream.seek(1024**2)
                    boot = stream.read(sector)
                    self.assertEqual(struct.unpack_from('<HB', boot, 11), (sector, 1))
                    hidden, sectors, fat_sectors = struct.unpack_from('<III', boot, 28)
                    self.assertEqual((hidden * sector, sectors * sector), (1024**2, mib * 1024**2))
                    reserved, copies = struct.unpack_from('<HB', boot, 14)
                    self.assertGreaterEqual(sectors - reserved - copies * fat_sectors, 65525)
                    backup, = struct.unpack_from('<H', boot, 50)
                    self.assertGreater(backup, 0)
                    stream.seek(1024**2 + backup * sector)
                    self.assertEqual(stream.read(sector), boot)
                with self.assertRaisesRegex(ValueError, 'metadata'):
                    next(ESP['read_esp'](disk, 'aaaaaaaa-1234-5678-9abc-123456789abc', sector, mib * 1024**2))
                with fat.open('r+b') as stream:
                    stream.seek(backup * sector + 28)
                    stream.write(b'\xff')
                with self.assertRaisesRegex(ValueError, 'backup boot'):
                    ESP['verify_esp'](fat, files, sector, PACK)
                with fat.open('r+b') as stream:
                    stream.seek(11)
                    stream.write(struct.pack('<H', 4608 - sector))
                with self.assertRaisesRegex(ValueError, 'geometry'):
                    ESP['verify_esp'](fat, files, sector, PACK)
                # Change file bytes in the final disk, keeping the GPT and FAT chains intact.
                fat.unlink()
                subprocess.run(['mcopy', '-o', '-i', f'{disk}@@1048576', '-', '::/LINUX.EFI'],
                               input=b'wrong', check=True)
                with self.assertRaisesRegex(ValueError, 'readback mismatch'):
                    ESP['verify_image'](disk, fat, PART, sector, files, PACK)


if __name__ == '__main__':
    unittest.main()
