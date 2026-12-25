#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Stage a file-only GPT/ESP image for the native fnOS EFI launcher."""
import argparse
from hashlib import file_digest
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import tempfile
from uuid import UUID, uuid5
from zlib import crc32

HERE = Path(__file__).resolve().parent
SECTOR_SIZES = (512, 4096)
ALIGNMENT = 1024**2
TABLE_BYTES = 128 * 128
ESP_TYPE = UUID('c12a7328-f81f-11d2-ba4b-00a0c93ec93b')
HEADER = struct.Struct('<8sIIIIQQQQ16sQIII')


def layout(part_uuid, sectors, sector_size=512):
    if sector_size not in SECTOR_SIZES:
        raise ValueError('logical sector size must be 512 or 4096')
    part = UUID(part_uuid)
    if str(part) != part_uuid or not part.int or sectors <= 0:
        raise ValueError('a canonical nonzero partition UUID and size are required')
    start = ALIGNMENT // sector_size
    table_blocks = TABLE_BYTES // sector_size
    backup_table = start + sectors
    total = backup_table + table_blocks + 1
    entries = bytearray(TABLE_BYTES)
    name = 'UMI-FNOS-EFI'.encode('utf-16le').ljust(72, b'\0')
    entries[:128] = struct.pack('<16s16sQQQ72s', ESP_TYPE.bytes_le, part.bytes_le,
                                start, backup_table - 1, 0, name)
    disk = uuid5(part, 'sm8250-umi-fnos-esp').bytes_le

    def header(current, alternate, table):
        data = bytearray(HEADER.pack(b'EFI PART', 0x10000, HEADER.size, 0, 0,
                                     current, alternate, 2 + table_blocks, backup_table - 1, disk, table,
                                     128, 128, crc32(entries)))
        struct.pack_into('<I', data, 16, crc32(data))
        return bytes(data).ljust(sector_size, b'\0')

    mbr = bytearray(sector_size)
    struct.pack_into('<B3sB3sII', mbr, 446, 0, b'\0\x02\0', 0xee, b'\xff\xff\xff',
                     1, min(total - 1, 0xffffffff))
    mbr[510:512] = b'\x55\xaa'
    return total, ((0, bytes(mbr)), (1, header(1, total - 1, 2)), (2, bytes(entries)),
                   (backup_table, bytes(entries)), (total - 1, header(total - 1, 1, backup_table)))


def read_esp(path, part_uuid, sector_size, size):
    """Validate both GPT copies and stream only the selected partition."""
    if sector_size not in SECTOR_SIZES or size % sector_size:
        raise ValueError('ESP size is not sector aligned')
    total, metadata = layout(part_uuid, size // sector_size, sector_size)
    with path.open('rb') as disk:
        if path.stat().st_size != total * sector_size:
            raise ValueError('GPT disk size mismatch')
        for lba, data in metadata:
            disk.seek(lba * sector_size)
            if disk.read(len(data)) != data:
                raise ValueError(f'GPT metadata readback mismatch at LBA {lba}')
        disk.seek(ALIGNMENT)
        while size:
            length = min(size, 1024**2)
            chunk = disk.read(length)
            if len(chunk) != length:
                raise ValueError('short ESP read')
            yield chunk
            size -= length


def write_disk(path, fat, part_uuid, sector_size=512):
    size = fat.stat().st_size
    if sector_size not in SECTOR_SIZES or size % sector_size:
        raise ValueError('ESP size is not sector aligned')
    total, metadata = layout(part_uuid, size // sector_size, sector_size)
    with path.open('xb') as disk, fat.open('rb') as source:
        disk.truncate(total * sector_size)
        for lba, data in metadata:
            disk.seek(lba * sector_size)
            disk.write(data)
        disk.seek(ALIGNMENT)
        shutil.copyfileobj(source, disk)
    with fat.open('rb') as source:
        for chunk in read_esp(path, part_uuid, sector_size, size):
            if source.read(len(chunk)) != chunk:
                raise ValueError('ESP readback mismatch')


def esp_size(sector_size):
    # FAT32 requires at least 65525 data clusters. 80 MiB only fits the 512-byte profile.
    if sector_size not in SECTOR_SIZES:
        raise ValueError('logical sector size must be 512 or 4096')
    return (260 if sector_size == 4096 else 80) * 1024**2


def stage_esp(fat, files, sector_size):
    size = esp_size(sector_size)
    start = ALIGNMENT // sector_size
    with fat.open('xb') as stream:
        stream.truncate(size)
    subprocess.run(['mkfs.fat', '--invariant', '-F', '32', '-S', str(sector_size),
                    '-s', '1', '-h', str(start), '-n', 'UMIFNOS', fat], check=True)
    if 'EFI/BOOT/BOOTAA64.EFI' in files:
        subprocess.run(['mmd', '-i', fat, '::/EFI', '::/EFI/BOOT'], check=True)
    for name, data in files.items():
        subprocess.run(['mcopy', '-i', fat, '-', '::/' + name], input=data, check=True)


def verify_esp(fat, files, sector_size, pack):
    size = esp_size(sector_size)
    start = ALIGNMENT // sector_size
    with fat.open('rb') as stream:
        bpb = stream.read(sector_size)
        if (len(bpb) != sector_size or struct.unpack_from('<HB', bpb, 11) != (sector_size, 1) or
                struct.unpack_from('<II', bpb, 28) != (start, size // sector_size)):
            raise ValueError('FAT geometry differs from the ESP layout')
        reserved, copies = struct.unpack_from('<HB', bpb, 14)
        table_size, flags = struct.unpack_from('<IH', bpb, 36)
        backup, = struct.unpack_from('<H', bpb, 50)
        clusters = size // sector_size - reserved - copies * table_size
        # Each data cluster and the two reserved entries need a 32-bit slot.
        if (not 0 < backup < reserved or copies != 2 or flags & 0x80 or
                clusters < 65525 or table_size * sector_size < (clusters + 2) * 4):
            raise ValueError('invalid FAT32 geometry')
        stream.seek(backup * sector_size)
        if stream.read(sector_size) != bpb:
            raise ValueError('FAT32 backup boot sector mismatch')
        stream.seek(reserved * sector_size)
        length = table_size * sector_size
        table = stream.read(length)
        if len(table) != length or stream.read(length) != table:
            raise ValueError('FAT32 allocation table copies differ or are truncated')
    pack['verify_fat'](fat, files, expected_size=size)


def verify_image(path, fat, part_uuid, sector_size, files, pack):
    if not path.is_file():
        raise ValueError('expected a regular GPT image file')
    with fat.open('xb') as stream:
        for chunk in read_esp(path, part_uuid, sector_size, esp_size(sector_size)):
            stream.write(chunk)
    verify_esp(fat, files, sector_size, pack)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', type=Path)
    parser.add_argument('output', type=Path, help='regular GPT image file, created exclusively unless verifying')
    parser.add_argument('--fnos-boot', type=Path, required=True)
    parser.add_argument('--fnos-boot-sha256', required=True)
    parser.add_argument('--fnos-root-uuid', required=True)
    parser.add_argument('--fnos-esp-uuid', required=True)
    parser.add_argument('--virt', action='store_true', help='stage the QEMU launcher')
    parser.add_argument('--verify-only', action='store_true', help='read back an existing GPT file without changing it')
    parser.add_argument('--sector-size', type=int, choices=SECTOR_SIZES, default=512,
                        help='logical bytes per GPT and FAT sector (default: 512)')
    args = parser.parse_args()
    pack = runpy.run_path(str(HERE / 'package-linux-efi.py'))
    files = pack['payloads'](None, args.build, args.virt, runtime_reset=True,
                             native_inputs=(args.fnos_boot, args.fnos_boot_sha256, args.fnos_root_uuid),
                             esp_uuid=args.fnos_esp_uuid)
    with tempfile.TemporaryDirectory() as tmp:
        fat = Path(tmp) / 'esp.fat'
        if args.verify_only:
            verify_image(args.output, fat, args.fnos_esp_uuid, args.sector_size, files, pack)
        else:
            stage_esp(fat, files, args.sector_size)
            verify_esp(fat, files, args.sector_size, pack)
            write_disk(args.output, fat, args.fnos_esp_uuid, args.sector_size)
    with args.output.open('rb') as image:
        print(file_digest(image, 'sha256').hexdigest(), args.output)


if __name__ == '__main__':
    main()
