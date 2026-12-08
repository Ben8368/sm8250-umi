# SPDX-License-Identifier: GPL-2.0-only
"""Test the artifact and credential gate using only generated input."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import docs_governance as dg  # noqa: E402
from governance_content import DTB_BASELINE, DTB_LOCK, check_sensitive_content  # noqa: E402


class SensitiveContent(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def put(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data.encode('utf-8') if isinstance(data, str) else data)

    def errors(self, *names):
        errors = []
        check_sensitive_content(self.root, names, errors)
        return errors

    def test_signed_urls_in_source_and_docs_are_redacted(self):
        sentinel = 'only-a-fake-test-value'
        for name, query in (('docs/test.md', 'X-Amz-Signature='), ('tools/test.PY', 'a=1&amp;sig='),
                            ('tools/test.sh', 'X-Goog-Signature='), ('tools/test', 'access_token=')):
            with self.subTest(name=name):
                url = 'https://example.test/x?' + query + sentinel
                self.put(name, f'URL="{url}"\n')
                self.assertEqual([f'{name}: signed or credential-bearing URL query'], self.errors(name))
                self.assertNotIn(sentinel, '\n'.join(self.errors(name)))

    def test_finds_literal_token_and_private_key_header(self):
        for value in ('gh' + 'p_' + 'Z' * 36, '-----BEGIN ' + 'OPENSSH PRIVATE KEY-----'):
            with self.subTest(kind=value[:3]):
                self.put('tools/test.sh', f'example={value}\n')
                self.assertEqual(['tools/test.sh: credential literal'], self.errors('tools/test.sh'))

    def test_detectors_placeholders_and_public_urls_are_not_secrets(self):
        text = ['rule = r"X-Amz-Signature|[?&](?:access_token|sig)="',
                'url = "https://example.test/docs?query=hello"']
        for suffix in ('$TOKEN', '${TOKEN}', '$token', '${token}', '$Mixed_2', '${_name2}',
                       '%3CREDACTED%3E', '<REDACTED>', 'REDACTED', ''):
            text.append('url = "https://example.test/x?' + 'sig=' + suffix + '"')
        self.put('tools/test.py', '\n'.join(text))
        self.assertEqual([], self.errors('tools/test.py'))

    def test_variable_prefix_does_not_exempt_a_literal_query_value(self):
        name = 'tools/test.sh'
        self.put(name, 'url = "https://example.test/x?' + 'sig=' + '${token}-literal-suffix"')
        self.assertEqual([f'{name}: signed or credential-bearing URL query'], self.errors(name))

    def test_binary_suffix_and_content(self):
        for name, data in (('boot/blob.IMG', b'text'), ('boot/blob.MbN', b'text'),
                           ('boot/extensionless', b'\x7fELFtest'), ('boot/opaque.dat', b'hello\0test'),
                           ('boot/android', b'ANDROID!'), ('boot/unknown', b'\xff\x01')):
            with self.subTest(name=name):
                self.put(name, data)
                self.assertEqual([f'{name}: binary/firmware artifacts must not be tracked'], self.errors(name))
        self.put('tools/extensionless', '#!/bin/sh\nprintf hello\n')
        self.assertEqual([], self.errors('tools/extensionless'))

    def test_snapshot_does_not_exempt_artifacts(self):
        name = 'platforms/qualcomm/sm8250/sources/display-90/new.bin'
        self.put(name, b'\0')
        self.assertTrue(self.errors(name))

    def test_baseline_exception_requires_exact_path_and_locked_bytes(self):
        binary = b'\xd0\x0d\xfe\xedsynthetic-dtb'
        self.put(DTB_BASELINE, binary)
        self.put(DTB_LOCK, json.dumps({'device_dtb_sha256': hashlib.sha256(binary).hexdigest()}))
        self.assertEqual([], self.errors(DTB_BASELINE))
        other = str(Path(DTB_BASELINE).with_name('copy.dtb').as_posix())
        self.put(other, binary)
        self.assertTrue(self.errors(other))
        self.put(DTB_BASELINE, binary + b'changed')
        self.assertIn('does not match its source lock', self.errors(DTB_BASELINE)[0])

    def test_governance_cli_does_not_echo_url_from_invalid_evidence(self):
        name = 'docs/examples.md'
        sentinel = 'fake-secret-for-output-regression'
        self.put(name, '```umi-evidence\n' + 'https://example.test/x?' + 'sig=' + sentinel + '\n```\n')
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            self.assertEqual(1, dg.main([self.root]))
        self.assertIn('signed or credential-bearing URL query', stderr.getvalue())
        self.assertNotIn('evidence record', stderr.getvalue())
        self.assertNotIn(sentinel, stderr.getvalue())
