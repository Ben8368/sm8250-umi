#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Test host slot preparation using synthetic Android v2 images."""
import gzip
import json
import os
from hashlib import sha256
from pathlib import Path
import runpy
import struct
import subprocess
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
    @unittest.skipUnless(os.name == 'posix', 'requires Bash')
    def test_auto_handoff_boundary(self):
        # Offline CI checks branching only. The sandbox exercises the real reads and hashes.
        env = {}
        for file in ('efi-lab.env', 'efi-slots.env'):
            for line in (HERE / file).read_text().splitlines():
                if line and not line.startswith('#'):
                    key, value = line.split('=', 1)
                    env[key] = value
        harness = '''
            run() { eval "${!1}"; }
            umi_slot() { umi_slot=$1; echo "select $1"; [[ $1 != "$reject" ]]; }
            umi_scan='[[ $reject != scan ]]'
            umi_check='echo "verify $umi_slot"; [[ $reject != "$umi_slot-data" && $reject != both ]]'
            umi_efi_start='echo "start $umi_slot"; false'
            serial_gadget='echo diagnostic'
            run bootcmd
        '''
        current = ['select current', 'verify current']
        previous = ['select previous', 'verify previous']
        for reject, actions in [('scan', []), ('none', current + ['start current']),
                                ('current', current[:1] + previous + ['start previous']),
                                ('current-data', current + previous + ['start previous']),
                                ('both', current + previous)]:
            with self.subTest(reject=reject):
                result = subprocess.run(['bash', '-uc', harness], check=True, text=True,
                                        capture_output=True, env=dict(env, reject=reject))
                self.assertEqual([line for line in result.stdout.splitlines()
                                  if not line.startswith('Umi:')], actions + ['diagnostic'])

    @unittest.skipUnless(os.name == 'posix', 'Linux filesystem operations')
    def test_publication(self):
        publish = runpy.run_path(str(HERE / 'publish-slot.py'))['publish']
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            boot, target = root / 'boot.img', root / '.umi-boot'
            data = fixture()
            boot.write_bytes(data)
            files, meta = SLOT['prepare'](boot, sha256(data).hexdigest(), ROOT)
            for name, value in files.items():
                (root / name).write_bytes(value)
            (root / 'boot.json').write_text(json.dumps(meta))
            current, previous = target / 'current.bin', target / 'previous.bin'
            with self.assertRaises(ValueError):
                publish(root, target, 'aaaaaaaa-1234-5678-9abc-123456789abc')
            first = publish(root, target, ROOT)
            old = current.read_bytes()
            self.assertEqual(len(old), 184)
            self.assertEqual(old[-32:].hex(), first.name)
            self.assertEqual(sha256(old[:-32]).digest(), old[-32:])
            self.assertFalse(previous.exists())
            (root / 'initramfs').write_bytes(b'next')
            with self.assertRaises(ValueError):
                publish(root, target, ROOT)
            self.assertEqual(current.read_bytes(), old)
            meta['files']['initramfs'] = dict(size=4, sha256=sha256(b'next').hexdigest())
            (root / 'boot.json').write_text(json.dumps(meta))
            new = publish(root, target, ROOT)
            self.assertNotEqual(new, first)
            self.assertEqual(publish(root, target, ROOT), new)
            self.assertEqual(previous.read_bytes(), old)
            current.write_bytes(b'truncated')
            with self.assertRaises(ValueError):
                publish(root, target, ROOT)
            self.assertEqual(previous.read_bytes(), old)

    @unittest.skipUnless(os.name == 'posix', 'Linux filesystem operations')
    def test_interrupted_publication_preserves_previous_fallback(self):
        module = runpy.run_path(str(HERE / 'publish-slot.py'))
        publish = module['publish']
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / '.umi-boot'
            for name, payload in (('first', b'first'), ('second', b'second'),
                                  ('third', b'third')):
                source = root / name
                source.mkdir()
                boot = root / f'{name}.img'
                data = fixture()
                boot.write_bytes(data)
                files, meta = SLOT['prepare'](boot, sha256(data).hexdigest(), ROOT)
                files['initramfs'] = payload
                meta['files'] = {key: {'size': len(value), 'sha256': sha256(value).hexdigest()}
                                 for key, value in files.items()}
                for key, value in files.items():
                    (source / key).write_bytes(value)
                (source / 'boot.json').write_text(json.dumps(meta))
            first = publish(root / 'first', target, ROOT)
            second = publish(root / 'second', target, ROOT)
            retained_fallback = (target / 'previous.bin').read_bytes()
            replace = module['replace']

            def interrupt_previous(path, data):
                if path.name == 'previous.bin':
                    raise OSError('simulated interruption')
                replace(path, data)

            publish_globals = publish.__globals__
            publish_globals['replace'] = interrupt_previous
            try:
                with self.assertRaisesRegex(OSError, 'simulated interruption'):
                    publish(root / 'third', target, ROOT)
            finally:
                publish_globals['replace'] = replace
            self.assertEqual((target / 'previous.bin').read_bytes(), retained_fallback)
            self.assertEqual((target / 'current.bin').read_bytes(), module['record'](
                root / 'third', ROOT))

    @unittest.skipUnless(os.name == 'posix', 'Linux filesystem operations')
    def test_retry_finishes_previous_after_initial_fallback_interruption(self):
        module = runpy.run_path(str(HERE / 'publish-slot.py'))
        publish = module['publish']
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / '.umi-boot'
            for name, payload in (('reference', b'reference'), ('candidate', b'candidate')):
                source = root / name
                source.mkdir()
                boot = root / f'{name}.img'
                data = fixture()
                boot.write_bytes(data)
                files, meta = SLOT['prepare'](boot, sha256(data).hexdigest(), ROOT)
                files['initramfs'] = payload
                meta['files'] = {key: {'size': len(value), 'sha256': sha256(value).hexdigest()}
                                 for key, value in files.items()}
                for key, value in files.items():
                    (source / key).write_bytes(value)
                (source / 'boot.json').write_text(json.dumps(meta))
            reference = publish(root / 'reference', target, ROOT)
            replace = module['replace']

            def interrupt_previous(path, data):
                if path.name == 'previous.bin':
                    raise OSError('simulated interruption')
                replace(path, data)

            publish_globals = publish.__globals__
            publish_globals['replace'] = interrupt_previous
            try:
                with self.assertRaisesRegex(OSError, 'simulated interruption'):
                    publish(root / 'candidate', target, ROOT)
            finally:
                publish_globals['replace'] = replace
            candidate = (target / 'current.bin').read_bytes()
            self.assertFalse((target / 'previous.bin').exists())
            self.assertTrue((target / 'pending.bin').is_file())
            publish(root / 'candidate', target, ROOT)
            self.assertEqual((target / 'current.bin').read_bytes(), candidate)
            self.assertEqual((target / 'previous.bin').read_bytes(),
                             module['record'](reference, ROOT))
            self.assertFalse((target / 'pending.bin').exists())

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
