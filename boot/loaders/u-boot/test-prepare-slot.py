#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Test host slot preparation using synthetic Android v2 images."""
import gzip
from hashlib import sha256
from pathlib import Path
import runpy
import struct
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SLOT = runpy.run_path(str(HERE / 'prepare-slot.py'))
PERSISTENT = runpy.run_path(str(HERE / 'make-persistent-env.py'))['make_environment']
PACK = runpy.run_path(str(SLOT['PACKER']))
ROOT = '12345678-1234-5678-9abc-123456789abc'


def fixture():
    header = bytearray(4096)
    header[:8] = b'ANDROID!'
    struct.pack_into('<10I', header, 8, 0, 0x8000, 0, 0x1000000, 0, 0, 0, 4096, 2, 0)
    struct.pack_into('<IQIIQ', header, 1632, 0, 0, 1660, 0, 0x1f00000)
    image = bytearray(256)
    image[:2] = b'MZ'
    image[56:60] = b'ARMd'
    struct.pack_into('<I', image, 60, 64)
    image[64:70] = b'PE\0\0\x64\xaa'
    image[88:90] = b'\x0b\x02'
    image[156:158] = b'\x0a\0'
    dtb = b'\xd0\x0d\xfe\xed' + struct.pack('>I', 40) + bytes(32)
    options = f'root=UUID={ROOT} rootfstype=btrfs rootflags=subvolid=5 rootwait'
    return PACK['pack_boot'](header, gzip.compress(image, mtime=0),
                             gzip.compress(b'initrd', mtime=0), dtb, options.encode())


class SlotTest(unittest.TestCase):
    def test_persistent_environment(self):
        fields = [f'umi_{name}_{field}={value}' for name in ('image', 'initrd', 'dtb')
                  for field, value in (('size', '0x1000'), ('sha', 'a' * 64))]
        fields.append(f'bootargs=root=UUID={ROOT} rootfstype=btrfs rootflags=subvolid=5')
        source = '\n'.join(fields) + '\n'
        env = PERSISTENT(source)
        self.assertIn('bootcmd=run serial_gadget; run umi_efi_persist', env)
        for invalid in (source + 'bootcmd=reset\n', source.replace('0x1000', '0x0', 1),
                        source.replace('rootfstype=btrfs', 'rootfstype=btrfs;reset'),
                        source.replace('rootfstype=btrfs', 'root=/dev/sda rootfstype=btrfs')):
            with self.assertRaises(ValueError):
                PERSISTENT(invalid)

    def test_prepare(self):
        with tempfile.TemporaryDirectory() as directory:
            boot = Path(directory) / 'boot.img'
            data = fixture()
            boot.write_bytes(data)
            digest = sha256(data).hexdigest()
            files, manifest = SLOT['prepare'](boot, digest, ROOT)
            self.assertEqual(set(files), {'Image', 'initramfs', 'umi.dtb'})
            self.assertEqual(gzip.decompress(files['initramfs']), b'initrd')
            for name, value in files.items():
                self.assertEqual(manifest['files'][name],
                                 {'size': len(value), 'sha256': sha256(value).hexdigest()})
            with self.assertRaises(ValueError):
                SLOT['prepare'](boot, '0' * 64, ROOT)
            with self.assertRaises(ValueError):
                SLOT['prepare'](boot, digest, 'aaaaaaaa-1234-5678-9abc-123456789abc')
            bad_dtb = Path(directory) / 'bad.dtb'
            bad_dtb.write_bytes(b'\xd0\x0d\xfe\xed' + bytes(36))
            with self.assertRaises(ValueError):
                SLOT['prepare'](boot, digest, ROOT, bad_dtb)


if __name__ == '__main__':
    unittest.main()
