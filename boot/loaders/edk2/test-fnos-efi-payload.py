#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise native fnOS EFI payload validation using synthetic boot images."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import runpy
import struct
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
NATIVE = runpy.run_path(str(HERE / 'fnos-efi-payload.py'))
PACK = runpy.run_path(str(NATIVE['PACKER']))
ROOT = '12345678-1234-5678-9abc-123456789abc'


def fixture(cmdline):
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
    return PACK['pack_boot'](header, gzip.compress(image, mtime=0), gzip.compress(b'initrd', mtime=0),
                             b'\xd0\x0d\xfe\xed' + bytes(36), cmdline.encode())


class NativePayloadTest(unittest.TestCase):
    def test_temporary_survey(self):
        probe = runpy.run_path(str(HERE / 'prepare-fnos-survey.py'))
        order = probe['ORDER']
        expected = probe['EXPECTED']
        files = [(order, expected), ('scripts/init-bottom/udev', b'udev'),
                 ('usr/sbin/modprobe', b'kmod'), ('usr/lib/modules/test/kernel/net/qrtr/qrtr.ko', b'module')]

        def archive(members):
            return gzip.compress(b''.join(probe['entry'](path, i, 0o100644, data)
                                          for i, (path, data) in enumerate(members, 1))
                                 + probe['entry']('TRAILER!!!', 0, 0, b''))

        result = probe['instrument'](archive(files), b'bb')
        entries = {f.name: f.raw for f in probe['entries'](gzip.decompress(result))}
        self.assertIn(probe['CALL'] + expected, entries[order])
        self.assertIn(b'UMI_RELAY', entries['umi-survey/probe'])
        self.assertIn(b'bb', entries['umi-survey/busybox'])
        for invalid in (result, archive(files[:-1]), archive(files + files),
                        archive([(order, b'changed'), *files[1:]]), archive(files) * 2):
            with self.assertRaises(ValueError):
                probe['instrument'](invalid, b'bb')

    def test_native_payload(self):
        cmd = f'console=tty0 root=UUID={ROOT} rootfstype=btrfs rootflags=subvolid=5 rootwait'
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'boot.img'
            data = fixture(cmd)
            path.write_bytes(data)
            digest = sha256(data).hexdigest()
            image, initrd, options = NATIVE['payload'](path, digest, ROOT)
            self.assertEqual(options, cmd)
            self.assertEqual(gzip.decompress(initrd), b'initrd')
            header = NATIVE['header'](image, initrd, options, True)
            self.assertIn('#define FNOS_EFI 1', header)
            self.assertIn('console=ttyAMA0 root=UUID=', header)
            esp = NATIVE['header'](image, initrd, options, True, ROOT)
            self.assertIn('#define FNOS_ESP 1', esp)
            self.assertIn('0x78, 0x56, 0x34, 0x12', esp)
            with self.assertRaises(ValueError):
                NATIVE['header'](image, initrd, options, True, 'invalid')
            with self.assertRaises(ValueError):
                NATIVE['payload'](path, '0' * 64, ROOT)
            with self.assertRaises(ValueError):
                NATIVE['payload'](path, digest, 'invalid')
            with self.assertRaisesRegex(ValueError, 'differs from the native boot image'):
                NATIVE['payload'](path, digest, 'aaaaaaaa-1234-5678-9abc-123456789abc')

    def test_ufs_payload_placement(self):
        payloads = runpy.run_path(str(HERE / 'package-linux-efi.py'))['payloads']
        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp)
            boot = build / 'boot.img'
            data = fixture(f'root=UUID={ROOT} rootfstype=btrfs rootflags=subvolid=5')
            boot.write_bytes(data)
            digest = sha256(data).hexdigest()
            image, initrd, _ = NATIVE['payload'](boot, digest, ROOT)
            identity = NATIVE['TOOLS']['payload_id'](image, initrd)
            manifest = {'runtime_reset': True, 'fnos_boot_sha256': digest, 'fnos_root_uuid': ROOT,
                        'umi_ufs_handoff_identity': True}
            launcher = build / 'AARCH64/UmiPhysicalEspBoot.efi'
            launcher.parent.mkdir()
            manifest_path = build / 'overlay-manifest.json'

            capability = runpy.run_path(str(HERE / 'physical-esp-capability.py'))
            fd = build / 'SILICIUM_UEFI.fd'
            fd.write_bytes(b'firmware volume v1')

            def record(marker, gate=False):
                launcher.write_bytes(image + (identity + marker).encode('utf-16le') +
                                     (capability['MARKER'] if gate else b''))
                manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
                record_path = build / capability['RECORD']
                paths = [manifest_path, launcher, fd]
                if gate:
                    capability['main'](build)
                    paths.append(record_path)
                elif record_path.exists():
                    record_path.unlink()
                (build / 'SHA256SUMS').write_text(''.join(
                    f'{sha256(path.read_bytes()).hexdigest()}  {path.relative_to(build).as_posix()}\n'
                    for path in paths), encoding='utf-8')

            inputs = dict(runtime_reset=True, native_inputs=(boot, digest, ROOT))
            files = {'LINUX.EFI': image, 'INITRD.GZ': initrd}
            record('Umi UFS GPT verified; DMA stopped')
            self.assertEqual(payloads(None, build, False, **inputs, umi_wrapper=True), files)
            with self.assertRaisesRegex(ValueError, 'different ESP selector'):
                payloads(None, build, False, **inputs, esp_uuid=ROOT, umi_wrapper=True)
            manifest['fnos_esp_uuid'] = ROOT
            record('Umi UFS GPT verified; DMA stopped')
            with self.assertRaisesRegex(ValueError, 'pre-start quiesce'):
                payloads(None, build, False, **inputs, esp_uuid=ROOT, umi_wrapper=True)
            record('Umi physical ESP selected')
            with self.assertRaisesRegex(ValueError, 'pre-start quiesce'):
                payloads(None, build, False, **inputs, esp_uuid=ROOT, umi_wrapper=True)
            record('Umi physical ESP selected', gate=True)
            self.assertEqual(payloads(None, build, False, **inputs, esp_uuid=ROOT), files)
            self.assertEqual(payloads(None, build, False, **inputs, esp_uuid=ROOT, umi_wrapper=True), {})
            # Even a rechecksummed older FD cannot be paired with the new launcher.
            fd.write_bytes(b'older firmware volume')
            sums = build / 'SHA256SUMS'
            lines = sums.read_text().splitlines()
            sums.write_text('\n'.join(
                f'{sha256(fd.read_bytes()).hexdigest()}  {fd.name}' if line.endswith('  ' + fd.name) else line
                for line in lines) + '\n', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'does not match'):
                payloads(None, build, False, **inputs, esp_uuid=ROOT, umi_wrapper=True)
            manifest['umi_ufs_handoff_identity'] = False
            record('Umi physical ESP selected')
            with self.assertRaisesRegex(ValueError, 'requires the Umi UFS handoff'):
                payloads(None, build, False, **inputs, esp_uuid=ROOT, umi_wrapper=True)

    def test_reject_probe_and_non_btrfs(self):
        for suffix in ('rdinit=/umi-efi', 'init=/bin/sh'):
            data = fixture(f'root=UUID={ROOT} rootfstype=btrfs rootflags=subvolid=5 {suffix}')
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'boot.img'
                path.write_bytes(data)
                with self.assertRaises(ValueError):
                    NATIVE['payload'](path, sha256(data).hexdigest(), ROOT)


if __name__ == '__main__':
    unittest.main()
