# SPDX-License-Identifier: GPL-2.0-only
"""Synthetic evidence records exercise field semantics, not authenticity."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import governance_evidence as evidence  # noqa: E402


GOOD_RECORD = {
    "level": "L2", "claim": "c", "result": "PASS", "date": "2026-12-07", "environment": "e",
    "origin": "ci", "repository": "o/r", "branch": "main", "source_sha": "a" * 40, "linux_sha": "b" * 40,
    "profile": "csot-90", "toolchain": "t", "config": "k", "artifact_sha256": "c" * 64,
    "commands": "x", "exit": "0", "scope": "s", "not_covered": "n", "ci_run_id": "1", "ci_attempt": "1",
}


def record_errors(**changes):
    record = {k: v for k, v in {**GOOD_RECORD, **changes}.items() if v is not None}
    errors = []
    evidence.check_record("test", record, errors)
    return errors


class EvidenceRecords(unittest.TestCase):
    def test_valid_record(self):
        self.assertEqual([], record_errors())

    def test_not_run_needs_no_hashes(self):
        self.assertEqual([], record_errors(result="NOT RUN", exit="NOT APPLICABLE: no command ran",
                                            source_sha=None, artifact_sha256=None))

    def test_missing_common_field(self):
        self.assertTrue(any("missing" in e for e in record_errors(not_covered=None)))

    def test_unknown_result_word(self):
        self.assertTrue(any("invalid result" in e for e in record_errors(result="OK")))

    def test_pass_requires_level_fields(self):
        self.assertTrue(any("requires artifact_sha256" in e for e in record_errors(artifact_sha256=None)))

    def test_short_digest(self):
        self.assertTrue(any("artifact_sha256" in e for e in record_errors(artifact_sha256="c" * 63)))

    def test_ci_origin_needs_run_and_attempt(self):
        self.assertTrue(any("ci_run_id" in e for e in record_errors(ci_run_id=None)))

    def test_emulator_is_not_l3(self):
        errors = record_errors(level="L3", environment="QEMU 9.0", device="umi", variant="csot",
                               authorization="record")
        self.assertTrue(any("emulator" in e for e in errors))

    def test_l2_needs_linux_or_firmware_sha(self):
        self.assertTrue(any("linux_sha or firmware_sha" in e for e in record_errors(linux_sha=None)))

    def test_bad_exit_value(self):
        self.assertTrue(any("exit must" in e for e in record_errors(exit="ok")))


    def assertRejected(self, message, **changes):
        errors = record_errors(**changes)
        self.assertTrue(any(message in error for error in errors), errors)

    def test_pass_requires_zero_if_exit_is_numeric(self):
        for value in ('1', '-1', '31'):
            with self.subTest(value=value):
                self.assertRejected('PASS requires exit 0', exit=value)

    def test_pass_allows_independent_step_result_without_numeric_exit(self):
        self.assertEqual([], record_errors(exit='NOT APPLICABLE: CI step conclusions only'))

    def test_invalid_exit_has_no_reason_or_wrong_format(self):
        for value in ('NOT APPLICABLE', 'NOT APPLICABLE: UNKNOWN', 'NOT APPLICABLEjunk', '1.0', '+1', '１'):
            with self.subTest(value=value):
                self.assertRejected('exit must', exit=value)

    def test_unexecuted_record_cannot_have_an_exit(self):
        for result in ('NOT RUN', 'NOT APPLICABLE'):
            with self.subTest(result=result):
                self.assertRejected('requires NOT APPLICABLE', result=result, exit='0')
                self.assertEqual([], record_errors(result=result, exit='NOT APPLICABLE: no command ran'))

    def test_non_pass_is_not_equivalent_to_a_nonzero_exit(self):
        for result in ('UNKNOWN', 'BLOCKED', 'FAIL'):
            for value in ('0', '-1', 'NOT APPLICABLE: no comparable exit'):
                with self.subTest(result=result, value=value):
                    self.assertEqual([], record_errors(result=result, exit=value))

    def test_pass_source_and_artifact_must_be_identified(self):
        for level, key, width in (('L1', 'source_sha', 40), ('L2', 'artifact_sha256', 64),
                                  ('L3', 'source_sha', 40), ('L3', 'artifact_sha256', 64)):
            for value in ('', '   ', 'UNKNOWN', 'NOT APPLICABLE: not supplied', '0' * width):
                with self.subTest(level=level, key=key, value=value):
                    self.assertRejected(f'requires {key}', level=level, **{key: value})

    def test_l2_firmware_only_can_omit_linux_or_explain_na(self):
        for value in (None, 'NOT APPLICABLE: firmware build without Linux'):
            with self.subTest(value=value):
                self.assertEqual([], record_errors(linux_sha=value, firmware_sha='d' * 40))

    def test_na_cannot_replace_all_component_commits(self):
        self.assertRejected('requires linux_sha or firmware_sha', linux_sha='NOT APPLICABLE: no Linux',
                            firmware_sha='NOT APPLICABLE: no firmware')
        self.assertRejected('linux_sha must', linux_sha='NOT APPLICABLE', firmware_sha='d' * 40)

    def test_l3_needs_named_device_variant_and_authorization(self):
        fields = dict(level='L3', environment='Physical bench', device='xiaomi-umi', variant='CSOT 90 Hz',
                      authorization='Approved bench session record')
        self.assertEqual([], record_errors(**fields))
        for key in ('device', 'variant', 'authorization'):
            for value in ('', '  ', 'UNKNOWN', 'N/A', 'NOT APPLICABLE: not provided'):
                with self.subTest(key=key, value=value):
                    self.assertRejected(f'requires {key}', **(fields | {key: value}))

    def test_l3_physical_device_may_use_a_synthetic_workload(self):
        fields = dict(level='L3', environment='Physical Xiaomi Umi; synthetic I/O workload',
                      device='xiaomi-umi', variant='CSOT', authorization='Approved bench session record')
        self.assertEqual([], record_errors(**fields))

    def test_l3_disallows_non_device_environment_or_device(self):
        for key, value in (('environment', 'Linux host regression'), ('environment', 'QEMU'),
                           ('environment', '主机测试'), ('device', 'emulator'), ('device', 'qemu-system-aarch64')):
            with self.subTest(key=key, value=value):
                fields = dict(level='L3', device='xiaomi-umi', variant='CSOT', authorization='record')
                self.assertRejected('cannot be L3', **(fields | {key: value}))
        self.assertEqual([], record_errors(level='L1', environment='QEMU'))

    def test_ci_numbers_must_be_positive_and_bounded(self):
        for key, too_large in (('ci_run_id', 2**63), ('ci_attempt', 2**31)):
            for value in ('0', '-1', '01', '１', '2.0', str(too_large), '1' * 5000):
                with self.subTest(key=key, value=value[:20]):
                    self.assertRejected(f'positive decimal {key}', **{key: value})
            self.assertEqual([], record_errors(**{key: str(too_large - 1)}))
        self.assertRejected('ci_run_id requires CI origin', origin='local')
        self.assertRejected('origin must be', origin='UNKNOWN')

    def test_date_must_be_on_calendar(self):
        self.assertEqual([], record_errors(date='2024-02-29'))
        for value in ('2026-02-29', '0000-01-01', '2026-04-31', '2026-13-01', '2026-2-01', '２０２６-01-01'):
            with self.subTest(value=value):
                self.assertRejected('invalid date', date=value)
