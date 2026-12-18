# SPDX-License-Identifier: GPL-2.0-only
"""Check that the GPI patch preserves the old ST FTS staging result."""
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch


KERNEL = Path(__file__).resolve().parents[1]
GPI = 'drivers/dma/qcom/gpi.c'
PREVIOUS = b'\t{ .compatible = "qcom,sm8250-gpi-dma", .data = (void *)0x0 },\n'
WRAP1 = b'\t{ .compatible = "qcom,sm8250-gpi-dma-1", .data = (void *)0x6000 },\n'


class TouchStaging(unittest.TestCase):
    def setUp(self):
        self.linux = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        subprocess.run(['git', '-C', self.linux, 'init', '-q'], check=True)
        for name in ('drivers/dma/qcom', 'drivers/input/touchscreen', 'board'):
            (self.linux / name).mkdir(parents=True)
        self.gpi = self.linux / GPI
        filename = KERNEL.parents[3] / 'platforms/qualcomm/sm8250/kernel/patches/sm8250-6.18/0076-dma-qcom-gpi-add-sm8250-wrap1.patch'
        lines = filename.read_bytes().splitlines(keepends=True)
        start = next(index for index, line in enumerate(lines) if line.startswith(b'@@ '))
        self.baseline = b''.join(line[1:] for line in lines[start + 1:] if line.startswith(b' '))
        self.gpi.write_bytes(self.baseline)

    def stage(self, mode):
        with patch.dict(os.environ, {'CSOT_TOUCH': mode}):
            runpy.run_path(str(KERNEL / 'drivers/touch/65-touch.py'), init_globals={
                'here': KERNEL, 'linux': self.linux, 'board': self.linux / 'board',
                'csot': self.linux / 'board/csot.dts', 'os': os,
                'append': lambda path, text: None,
            })

    def test_off_keeps_gpi_and_touch_enabled_matches_old_edit(self):
        self.stage('off')
        self.assertEqual(self.baseline, self.gpi.read_bytes())
        expected = self.baseline.replace(PREVIOUS, PREVIOUS + WRAP1)
        self.assertNotEqual(expected, self.baseline)
        for _ in range(2):
            self.stage('st-fts')
            self.assertEqual(expected, self.gpi.read_bytes())
        self.assertTrue((self.linux / 'drivers/input/touchscreen/umi-st-fts.c').is_file())

    def test_conflicting_entry_stops_before_staging_touch_driver(self):
        conflict = self.baseline.replace(PREVIOUS, PREVIOUS + WRAP1.replace(b'0x6000', b'0x6001'))
        self.gpi.write_bytes(conflict)
        with self.assertRaisesRegex(ValueError, 'Review the SM8250 GPI DMA match table'):
            self.stage('st-fts')
        self.assertEqual(conflict, self.gpi.read_bytes())
        self.assertFalse((self.linux / 'drivers/input/touchscreen/umi-st-fts.c').exists())
