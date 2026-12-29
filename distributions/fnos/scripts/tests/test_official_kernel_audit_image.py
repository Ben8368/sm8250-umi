# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import runpy
import struct
import tempfile
import unittest


class QseecomImagePatchTests(unittest.TestCase):
    RELEASE = '6.18.18.c1275-trim'
    BASE = 0xffff800080000000
    RVA = 0x20000
    SYMBOL = 'qcom_scm_qseecom_get_version'

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.compat = runpy.run_path(str(Path(__file__).parents[1] / 'umi_official_compat.py'))
        boot = self.root / 'boot'
        boot.mkdir()
        (boot / ('config-' + self.RELEASE)).write_text('CONFIG_QCOM_QSEECOM=y\n')
        self.write_map(self.SYMBOL)
        image = bytearray(0x30000)
        image[:2] = b'MZ'
        struct.pack_into('<I', image, 0x3c, 0x40)
        image[0x40:0x44] = b'PE\0\0'
        struct.pack_into('<H', image, 0x46, 1)
        struct.pack_into('<H', image, 0x54, 0)
        struct.pack_into('<IIII', image, 0x58 + 8, 0x20000, 0x10000, 0x20000, 0x10000)
        struct.pack_into('<IIII', image, self.RVA, 0xd503201f, 0xd503201f,
                         0xd503233f, 0xa9b57bfd)
        self.image = bytes(image)

    def write_map(self, symbol):
        lines = f'{self.BASE:016x} T _text\n'
        if symbol:
            lines += f'{self.BASE + self.RVA:016x} t {symbol}\n'
        (self.root / 'boot' / ('System.map-' + self.RELEASE)).write_text(lines)

    def patch(self, image=None):
        return self.compat['patch_qseecom_image'](
            self.image if image is None else image, self.root, self.RELEASE)

    def test_skips_version_query_at_body_entry(self):
        patched, report = self.patch()
        self.assertEqual(struct.unpack_from('<II', patched, self.RVA), (0xd503201f, 0xd503201f))
        self.assertEqual(struct.unpack_from('<II', patched, self.RVA + 8), (0x12800000, 0xd65f03c0))
        self.assertTrue(report['enabled'])
        self.assertEqual(report['offset'], hex(self.RVA))
        again, report = self.patch(patched)
        self.assertEqual(again, patched)
        self.assertTrue(report['already_patched'])

    def test_disabled_without_qseecom_config(self):
        (self.root / 'boot' / ('config-' + self.RELEASE)).write_text('# CONFIG_QCOM_QSEECOM is not set\n')
        patched, report = self.patch()
        self.assertEqual(patched, self.image)
        self.assertEqual(report, {'enabled': False})

    def test_missing_symbol_and_unknown_prologue_fail(self):
        self.write_map(None)
        with self.assertRaisesRegex(ValueError, 'missing qcom_scm_qseecom_get_version'):
            self.patch()
        self.write_map(self.SYMBOL)
        broken = bytearray(self.image)
        struct.pack_into('<I', broken, self.RVA + 8, 0xd503245f)
        with self.assertRaisesRegex(ValueError, 'unexpected qcom_scm_qseecom_get_version prologue'):
            self.patch(bytes(broken))


if __name__ == '__main__':
    unittest.main()
