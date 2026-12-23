#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Stage a file-only GPT/ESP image for the native fnOS EFI launcher."""
import argparse
from hashlib import sha256
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import tempfile
from uuid import UUID, uuid5
from zlib import crc32

HERE = Path(__file__).resolve().parent
SECTOR = 512
START = 2048
ESP_TYPE = UUID('c12a7328-f81f-11d2-ba4b-00a0c93ec93b')
HEADER = struct.Struct('<8sIIIIQQQQ16sQIII')


def layout(part_uuid, sectors):
    part = UUID(part_uuid)
    if str(part) != part_uuid or not part.int or sectors <= 0:
        raise ValueError('a canonical nonzero partition UUID and size are required')
    total = START + sectors + 33
    entries = bytearray(128 * 128)
    name = 'UMI-FNOS-EFI'.encode('utf-16le').ljust(72, b'\0')
    entries[:128] = struct.pack('<16s16sQQQ72s', ESP_TYPE.bytes_le, part.bytes_le,
                                START, START + sectors - 1, 0, name)
    disk = uuid5(part, 'sm8250-umi-fnos-esp').bytes_le

    def header(current, alternate, table):
        data = bytearray(HEADER.pack(b'EFI PART', 0x10000, HEADER.size, 0, 0,
                                     current, alternate, 34, total - 34, disk, table,
                                     128, 128, crc32(entries)))
        struct.pack_into('<I', data, 16, crc32(data))
        return bytes(data).ljust(SECTOR, b'\0')

    mbr = bytearray(SECTOR)
    struct.pack_into('<B3sB3sII', mbr, 446, 0, b'\0\x02\0', 0xee, b'\xff\xff\xff',
                     1, min(total - 1, 0xffffffff))
    mbr[510:] = b'\x55\xaa'
    return total, ((0, bytes(mbr)), (1, header(1, total - 1, 2)), (2, bytes(entries)),
                   (total - 33, bytes(entries)), (total - 1, header(total - 1, 1, total - 33)))


def write_disk(path, fat, part_uuid):
    size = fat.stat().st_size
    if size % SECTOR:
        raise ValueError('ESP size is not sector aligned')
    total, metadata = layout(part_uuid, size // SECTOR)
    with path.open('xb') as disk, fat.open('rb') as source:
        disk.truncate(total * SECTOR)
        for lba, data in metadata:
            disk.seek(lba * SECTOR)
            disk.write(data)
        disk.seek(START * SECTOR)
        shutil.copyfileobj(source, disk)
    with path.open('rb') as disk, fat.open('rb') as source:
        if path.stat().st_size != total * SECTOR:
            raise ValueError('GPT disk size mismatch')
        for lba, data in metadata:
            disk.seek(lba * SECTOR)
            if disk.read(len(data)) != data:
                raise ValueError('GPT metadata readback mismatch')
        disk.seek(START * SECTOR)
        if sha256(disk.read(size)).digest() != sha256(source.read()).digest():
            raise ValueError('ESP readback mismatch')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', type=Path)
    parser.add_argument('output', type=Path, help='new regular disk image file')
    parser.add_argument('--fnos-boot', type=Path, required=True)
    parser.add_argument('--fnos-boot-sha256', required=True)
    parser.add_argument('--fnos-root-uuid', required=True)
    parser.add_argument('--fnos-esp-uuid', required=True)
    parser.add_argument('--virt', action='store_true', help='stage the QEMU launcher')
    args = parser.parse_args()
    pack = runpy.run_path(str(HERE / 'package-linux-efi.py'))
    files = pack['payloads'](None, args.build, args.virt, runtime_reset=True,
                             native_inputs=(args.fnos_boot, args.fnos_boot_sha256, args.fnos_root_uuid),
                             esp_uuid=args.fnos_esp_uuid)
    with tempfile.TemporaryDirectory() as tmp:
        fat = Path(tmp) / 'esp.fat'
        with fat.open('xb') as stream:
            stream.truncate(pack['FAT_BYTES'])
        subprocess.run(['mkfs.fat', '--invariant', '-F', '32', '-n', 'UMIFNOS', fat], check=True)
        subprocess.run(['mmd', '-i', fat, '::/EFI', '::/EFI/BOOT'], check=True)
        for name, data in files.items():
            subprocess.run(['mcopy', '-i', fat, '-', '::/' + name], input=data, check=True)
        subprocess.run(['fsck.fat', '-n', fat], check=True)
        pack['verify_fat'](fat, files)
        write_disk(args.output, fat, args.fnos_esp_uuid)
    print(sha256(args.output.read_bytes()).hexdigest(), args.output)


if __name__ == '__main__':
    main()
