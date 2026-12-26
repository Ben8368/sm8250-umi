# SPDX-License-Identifier: GPL-2.0-only
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]
BOOT = HERE.parents[2] / 'boot/loaders/u-boot'


@unittest.skipUnless(os.name == 'posix', 'needs Linux directory sync and locks')
class TrialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(sys, 'path', [str(HERE), *sys.path]):
            import umi_ota_trial
            cls.ota = umi_ota_trial
            cls.t = umi_ota_trial.trial

    def setUp(self):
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

    def test_trial_does_not_replace_stable(self):
        self.assertEqual((self.dir / 'current.bin').read_bytes(), self.original)
        self.assertFalse((self.dir / 'previous.bin').exists())
        for source, trial in [(self.old, True), (self.new, False)]:
            with self.assertRaises(ValueError):
                self.t.SLOTS['publish'](source, self.dir, self.root, trial=trial)

    def test_only_confirm_exact_release_and_slot(self):
        with self.assertRaises(ValueError):
            self.finish(False)
        with self.assertRaises(ValueError):
            self.finish(True, '3-trim')
        self.params['umi.trial'] = 'a' * 64
        with self.assertRaises(ValueError):
            self.finish()
        self.assertEqual((self.dir / 'current.bin').read_bytes(), self.original)

    def test_rollback(self):
        self.params = self.t.boot_parameters(f'umi.policy=trial1 umi.slot={self.stable.name}')
        self.assertEqual(self.finish(False, '1-trim'), 'rolled-back')
        self.assertEqual((self.dir / 'current.bin').read_bytes(), self.original)
        self.assertEqual((self.dir / 'rolled-back.bin').read_bytes(), self.pending)
        self.assertFalse((self.dir / 'trial.bin').exists())

    def test_success(self):
        self.assertEqual(self.finish(), 'confirmed')
        self.assertEqual((self.dir / 'current.bin').read_bytes(), self.pending)
        self.assertEqual((self.dir / 'previous.bin').read_bytes(), self.original)

    def test_interrupted_promotion(self):
        original = self.t.SLOTS['replace']

        def fail(path, data):
            if path.name == 'current.bin':
                raise OSError('no space')
            original(path, data)

        with patch.dict(self.t.SLOTS, replace=fail):
            with self.assertRaises(OSError):
                self.finish()
        self.assertEqual((self.dir / 'current.bin').read_bytes(), self.original)
        self.assertEqual(self.finish(), 'confirmed')

    def test_already_promoted(self):
        with patch.object(os, 'replace', wraps=os.replace) as rename:
            real = rename._mock_wraps

            def loss(a, b):
                if b.name == 'confirmed.bin':
                    raise OSError('interrupted')
                real(a, b)

            rename.side_effect = loss
            with self.assertRaises(OSError):
                self.finish()
        del self.params['umi.trial']
        self.assertEqual(self.finish(), 'confirmed')
        self.assertEqual((self.dir / 'previous.bin').read_bytes(), self.original)

    def test_damage(self):
        (self.candidate / 'Image').write_bytes(b'bad')
        with self.assertRaises(ValueError):
            self.finish()
        self.assertEqual((self.dir / 'current.bin').read_bytes(), self.original)
        self.params = self.t.boot_parameters(f'umi.policy=trial1 umi.slot={self.stable.name}')
        self.assertEqual(self.finish(False, '1-trim'), 'rolled-back')

    def test_identity(self):
        for cmd in ['', 'umi.policy=trial1 umi.slot=x',
                    'umi.policy=trial1 umi.slot=' + '0' * 64 + ' umi.trial=x',
                    'umi.policy=trial1 umi.slot=' + '0' * 64 + ' umi.slot=y']:
            with self.assertRaises(ValueError):
                self.t.boot_parameters(cmd)

    def test_request_is_bound_to_digest(self):
        page = bytearray(b'\xff' * 4096)
        self.t.write_request(page, self.pending)
        self.assertEqual(page[:8], b'UMITRY01')
        self.assertEqual(page[8:40].hex(), self.candidate.name)
        self.assertEqual(page[40:], b'\xff' * (4096 - 40))

    def test_stopping_unit_alone_cannot_arm(self):
        queue = self.dir / 'requested'
        queue.write_text('2-trim')
        with patch.multiple(self.ota, DIR=self.dir, QUEUE=queue), \
                patch.dict(self.ota.SLOT, output=lambda *args: '1 poweroff.target start waiting'), \
                patch.object(self.t, 'arm') as arm:
            self.ota.stage()
            arm.assert_not_called()
        self.assertEqual(queue.read_text(), '2-trim')

    def test_postinst_queue(self):
        q = self.dir / 'requested'
        with patch.multiple(self.ota, DIR=self.dir, QUEUE=q):
            with self.assertRaises(ValueError):
                self.ota.queue('2-trim')
            (self.dir / 'trial.bin').unlink()
            self.ota.queue('2-trim')
            self.ota.queue('2-trim')
            for version in ['3-trim', '../bad-trim', '3-generic']:
                with self.assertRaises(ValueError):
                    self.ota.queue(version)
            self.assertEqual(q.read_text(), '2-trim')

    def test_firmware_policy(self):
        env = dict(line.split('=', 1) for line in (BOOT / 'efi-trial.env').read_text().splitlines())
        script = '''
        run() { eval "${!1}"; }
        umi_slot() { [[ $failure != missing ]]; }
        wdt() { [[ $failure != watchdog ]]; }
        reset() { echo reset; }
        setenv() { shift; echo "$*"; }
        umi_check='[[ $failure != corrupt ]]'
        umi_stable='echo stable'
        umi_efi_start='echo trial'
        run umi_auto
        '''
        for failure in ['missing', 'watchdog', 'corrupt', 'none']:
            result = subprocess.check_output(['bash', '-c', script], text=True,
                                             env=dict(os.environ, **env, failure=failure))
            if failure == 'none':
                self.assertEqual(result.strip().splitlines()[-2:], ['trial', 'reset'])
            else:
                self.assertEqual(result.strip(), 'stable')
