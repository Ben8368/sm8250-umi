"""Exercise the probe helper with simulated BQ25970 samples."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


@unittest.skipUnless(sys.platform.startswith('linux') and shutil.which('cc'),
                     'Linux host C compiler required')
class BootWatchdogTests(unittest.TestCase):
    def test_probe_samples(self):
        source = Path(__file__).with_name('bq_boot_watchdog_test.c')
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / 'test'
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            source, '-o', binary], check=True)
            subprocess.run([binary], check=True)

    @unittest.skipUnless(shutil.which('patch'), 'patch utility required')
    def test_probe_patch_applies_to_locked_source(self):
        root = Path(__file__).resolve().parents[5]
        source = root / 'platforms/qualcomm/sm8250/sources/display-90/kernel/power/bq25970_i2c.c'
        patch = Path(__file__).resolve().parents[1] / 'drivers/power/wired/bq25970-boot-watchdog.patch'
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / source.name
            target.write_text(source.read_text(encoding='utf-8'), encoding='utf-8')
            subprocess.run(['patch', '--batch', '--forward', '--fuzz=0', '--no-backup-if-mismatch',
                            '-i', patch, target], check=True)
            text = target.read_text(encoding='utf-8')
            self.assertIn('#include "bq25970-boot-watchdog.h"', text)
            self.assertLess(text.index('ret = bq25970_check_boot_watchdog'),
                            text.index('ret = bq25970_register_supply'))
            sample = source.with_name('bq25970_sample.c')
            target = Path(directory) / sample.name
            target.write_text(sample.read_text(encoding='utf-8'), encoding='utf-8')
            log_patch = patch.with_name('bq25970-fault-log.patch')
            subprocess.run(['patch', '--batch', '--forward', '--fuzz=0', '--no-backup-if-mismatch',
                            '-i', log_patch, target], check=True)
            self.assertIn('if (bq->psy && changed', target.read_text(encoding='utf-8'))
