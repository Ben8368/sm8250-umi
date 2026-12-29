# SPDX-License-Identifier: GPL-2.0-only
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]
BOOT = HERE.parents[2] / 'boot/loaders/u-boot'


@unittest.skipUnless(os.name == 'posix', 'needs Linux directory sync and locks')
class TrialFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(sys, 'path', [str(HERE), *sys.path]):
            import umi_ota_trial
            cls.ota = umi_ota_trial
            cls.t = umi_ota_trial.trial

    def setUp(self):
        publisher = patch.object(self.ota.status, 'show')
        publisher.start()
        self.addCleanup(publisher.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.dir = base / '.umi-boot'
        self.new, self.old = runpy.run_path(str(BOOT / 'test-efi-slots.py'))['synthetic_slots'](base)
        for folder, release in [(self.old, '1-trim'), (self.new, '2-trim')]:
            file = folder / 'boot.json'
            meta = json.loads(file.read_text())
            self.root = meta['root_uuid']
            file.write_text(json.dumps(dict(meta, release=release)))
        publish = self.t.SLOTS['publish']
        self.stable = publish(self.old, self.dir, self.root)
        self.original = (self.dir / 'current.bin').read_bytes()
        self.candidate = publish(self.new, self.dir, self.root, trial=True)
        self.pending = (self.dir / 'trial.bin').read_bytes()
        self.params = self.t.boot_parameters(
            f'umi.policy=trial1 umi.slot={self.candidate.name} umi.trial={self.candidate.name}')

    def finish(self, healthy=True, running='2-trim'):
        return self.t.finish(self.dir, self.root, self.params, running, healthy)
