# SPDX-License-Identifier: GPL-2.0-only
import errno
import json
import os
from unittest.mock import patch

from trial_fixture import TrialFixture


class TrialTests(TrialFixture):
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
