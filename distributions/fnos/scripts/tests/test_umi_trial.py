# SPDX-License-Identifier: GPL-2.0-only
import errno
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

    def test_trial_does_not_replace_stable(self):
        self.assertEqual((self.dir / 'current.bin').read_bytes(), self.original)
        self.assertFalse((self.dir / 'previous.bin').exists())
        for source, trial in [(self.old, True), (self.new, False)]:
            with self.assertRaises(ValueError):
                self.t.SLOTS['publish'](source, self.dir, self.root, trial=trial)

    def test_enroll_retries_transient_slot_read_eio(self):
        expected = (self.original, '1-trim')
        with patch.object(self.t, 'read_slot', side_effect=[
                OSError(errno.EIO, 'read failed'), expected]) as read, \
                patch.object(self.ota.time, 'sleep') as sleep:
            self.assertEqual(
                self.ota.read_slot_for_enroll(self.dir, self.root, 'current'), expected)
        self.assertEqual(read.call_count, 2)
        sleep.assert_called_once_with(1)

    def test_enrollment_io_error_preserves_every_slot_file(self):
        before = {path.relative_to(self.dir): path.read_bytes()
                  for path in self.dir.rglob('*') if path.is_file()}
        with patch.multiple(self.ota, DIR=self.dir), \
                patch.dict(self.ota.SLOT, root_uuid=lambda directory: self.root), \
                patch.object(self.t, 'read_slot', side_effect=OSError(errno.EIO, 'read failed')), \
                patch.object(self.ota.time, 'sleep'), \
                patch.object(self.ota, 'ensure_request_module') as ensure:
            with self.assertRaises(OSError) as raised:
                self.ota.enroll()
            ensure.assert_not_called()
        self.assertEqual(raised.exception.errno, errno.EIO)
        after = {path.relative_to(self.dir): path.read_bytes()
                 for path in self.dir.rglob('*') if path.is_file()}
        self.assertEqual(after, before)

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

    def recover_on_stable(self, report=None, requested='2-trim'):
        queue = self.dir / 'requested'
        volumes = self.dir / 'requested-volumes.json'
        queue.write_text(requested)
        volumes.write_text('{}')
        path = self.dir / 'trial.json'
        if report is not None:
            path.write_text(json.dumps(report))
        boot = ({'umi.slot': self.stable.name}, self.root, '1-trim')
        with patch.multiple(self.ota, DIR=self.dir, REPORT=path, QUEUE=queue), \
                patch.object(self.ota, 'running', return_value=boot), patch.object(os, 'sync'):
            self.ota.confirm()
            self.ota.confirm()  # Refresh on a later stable boot.
        self.assertFalse((self.dir / 'trial.bin').exists())
        self.assertEqual(queue.exists(), volumes.exists())
        state = self.ota.status.read(self.dir)
        self.assertEqual(state['state'], 'rolled-back')
        return state['candidate'], queue.read_text() if queue.exists() else None

    def test_interrupted_stage_ignores_stale_report(self):
        (self.dir / 'confirmed.bin').write_bytes(self.original)
        report = {'slot': str(self.stable), 'release': '1-trim'}
        self.assertEqual(self.recover_on_stable(report), ('2-trim', None))

    def test_interrupted_stage_without_report(self):
        self.assertEqual(self.recover_on_stable(), ('2-trim', None))

    def test_damaged_payload_uses_matching_report_only(self):
        (self.candidate / 'Image').write_bytes(b'bad')
        report = {'slot': str(self.candidate), 'release': '2-trim'}
        self.assertEqual(self.recover_on_stable(report), ('2-trim', None))

    def test_damaged_payload_does_not_cancel_unrelated_request(self):
        (self.candidate / 'Image').write_bytes(b'bad')
        report = {'slot': str(self.stable), 'release': '1-trim'}
        self.assertEqual(self.recover_on_stable(report, '1-trim'), (None, '1-trim'))

    def test_truncated_manifest_cannot_identify_release_by_suffix(self):
        (self.dir / 'trial.bin').write_bytes(self.pending[-32:])
        report = {'slot': str(self.candidate), 'release': '2-trim'}
        self.assertEqual(self.recover_on_stable(report), (None, '2-trim'))

    def test_cold_fallback_recovers_previous_even_when_current_is_corrupt(self):
        (self.dir / 'previous.bin').write_bytes(self.original)
        (self.dir / 'current.bin').write_bytes(b'corrupt')
        self.params = self.t.boot_parameters(f'umi.policy=trial1 umi.slot={self.stable.name}')
        self.assertEqual(self.finish(False, '1-trim'), 'rolled-back')
        self.assertEqual((self.dir / 'current.bin').read_bytes(), self.original)
        self.assertEqual((self.dir / 'previous.bin').read_bytes(), self.original)
        self.assertEqual((self.dir / 'rolled-back.bin').read_bytes(), self.pending)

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
        request = self.t.request_bytes(self.pending)
        self.assertEqual(request[:8], b'UMITRY01')
        self.assertEqual(request[8:].hex(), self.candidate.name)
        with self.assertRaises(ValueError):
            self.t.request_bytes(b'short')

    def test_request_driver_is_preloaded_for_trial(self):
        self.assertIn('umi-trial-memory', self.ota.SLOT['BSP']['NAMES'])
        self.assertIn('umi-trial-memory', self.ota.SLOT['COMPAT']['EARLY'])

    def test_request_driver_must_match_running_kernel(self):
        with patch.object(self.ota.platform, 'release', return_value='2-trim'):
            with self.assertRaisesRegex(ValueError, 'running kernel'):
                self.ota.ensure_request_module('1-trim')

    def test_fallback_requires_installed_package_set(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        modules = Path(temp.name)
        release = '1-trim'
        tree = modules / release
        tree.mkdir()
        (tree / 'modules.dep').write_text('')
        with patch.object(self.ota, 'installed', side_effect=ValueError('missing package')) as check:
            with self.assertRaisesRegex(ValueError, 'missing package'):
                self.ota.require_fallback(release, modules)
        check.assert_called_once_with(release)

    def test_fallback_requires_module_tree(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        modules = Path(temp.name)
        with patch.object(self.ota, 'installed') as check:
            with self.assertRaisesRegex(ValueError, 'missing stable modules'):
                self.ota.require_fallback('1-trim', modules)
        check.assert_called_once_with('1-trim')

    def test_fallback_accepts_installed_module_tree(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        modules = Path(temp.name)
        tree = modules / '1-trim'
        module = tree / 'kernel/test.ko'
        module.parent.mkdir(parents=True)
        (tree / 'modules.dep').write_text('')
        module.write_bytes(b'ko')
        package_files = ['/usr/lib/modules/1-trim/modules.dep',
                         '/usr/lib/modules/1-trim/kernel/test.ko']
        with patch.object(self.ota, 'installed') as check:
            self.ota.require_fallback('1-trim', modules, package_files=package_files)
        check.assert_called_once_with('1-trim')

    def test_fallback_rejects_missing_owned_module_file(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        modules = Path(temp.name)
        tree = modules / '1-trim'
        tree.mkdir()
        (tree / 'modules.dep').write_text('')
        package_files = ['/usr/lib/modules/1-trim/modules.dep',
                         '/usr/lib/modules/1-trim/kernel/test.ko']
        with patch.object(self.ota, 'installed') as check:
            with self.assertRaisesRegex(ValueError, 'incomplete stable module package'):
                self.ota.require_fallback('1-trim', modules, package_files=package_files)
        check.assert_called_once_with('1-trim')

    def test_fallback_checks_trim_module_package_files(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        modules = root / 'modules'
        modules_trim = root / 'modules_trim'
        module_tree = modules / '1-trim'
        module_tree.mkdir(parents=True)
        (module_tree / 'modules.dep').write_text('')
        package_files = ['/usr/lib/modules/1-trim/modules.dep',
                         '/usr/lib/modules_trim/1-trim/vendor/test.ko']
        with patch.object(self.ota, 'installed') as check:
            with self.assertRaisesRegex(ValueError, 'incomplete stable module package'):
                self.ota.require_fallback('1-trim', modules, modules_trim, package_files)
            module = modules_trim / '1-trim/vendor/test.ko'
            module.parent.mkdir(parents=True)
            module.write_bytes(b'ko')
            self.ota.require_fallback('1-trim', modules, modules_trim, package_files)
        self.assertEqual(check.call_count, 2)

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
        with patch.multiple(self.ota, DIR=self.dir, QUEUE=q), \
                patch.object(self.ota.health, 'snapshot', return_value={'/vol1': 'btrfs'}), \
                patch.dict(self.ota.SLOT, root_uuid=lambda directory: self.root):
            with self.assertRaises(ValueError):
                self.ota.queue('2-trim')
            (self.dir / 'trial.bin').unlink()
            q.write_text('1-trim')
            self.ota.queue('1-trim')
            self.assertFalse(q.exists())
            self.ota.queue('2-trim')
            self.ota.queue('2-trim')
            for version in ['3-trim', '../bad-trim', '3-generic']:
                with self.assertRaises(ValueError):
                    self.ota.queue(version)
            self.assertEqual(q.read_text(), '2-trim')
            self.assertEqual(json.loads((self.dir / 'requested-volumes.json').read_text()),
                             {'/vol1': 'btrfs'})

    def test_postinst_abort_cancels_only_matching_release(self):
        q = self.dir / 'requested'
        q.write_text('2-trim')
        with patch.multiple(self.ota, DIR=self.dir, QUEUE=q):
            self.ota.cancel('1-trim')
            self.assertEqual(q.read_text(), '2-trim')
            self.ota.cancel('2-trim')
            self.assertFalse(q.exists())
            self.ota.cancel('2-trim')

    def test_firmware_policy(self):
        env = dict(line.split('=', 1) for line in (BOOT / 'efi-trial.env').read_text().splitlines())
        script = '''
        run() { eval "${!1}"; }
        umi_slot() {
            if [[ $1 = note ]]; then echo "$2"; return 0; fi
            [[ $failure != missing ]]
        }
        wdt() { [[ $failure != watchdog ]]; }
        reset() { echo reset; }
        setenv() { shift; echo "$*"; }
        umi_check='[[ $failure != corrupt ]]'
        umi_stable='echo stable'
        umi_efi_start='echo trial; [[ $failure != efi ]]'
        run umi_auto
        '''
        for failure, expected in {
            'missing': ['stable'],
            'watchdog': ['watchdog-rejected', 'stable'],
            'corrupt': ['payload-rejected', 'stable'],
            'none': ['handoff-started', 'trial', 'efi-returned', 'reset'],
            'efi': ['handoff-started', 'trial', 'efi-returned', 'reset'],
        }.items():
            result = subprocess.check_output(['bash', '-c', script], text=True,
                                             env=dict(os.environ, **env, failure=failure))
            self.assertEqual([line for line in result.splitlines() if 'umi.trial=' not in line],
                             expected)
