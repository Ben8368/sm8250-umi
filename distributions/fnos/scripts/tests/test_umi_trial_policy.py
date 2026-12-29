# SPDX-License-Identifier: GPL-2.0-only
import json
import os
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

from trial_fixture import BOOT, TrialFixture


class TrialPolicyTests(TrialFixture):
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
