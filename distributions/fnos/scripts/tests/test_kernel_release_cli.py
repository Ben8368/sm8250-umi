# SPDX-License-Identifier: GPL-2.0-only
"""Check the standalone kernel CLI before any catalog access."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[4] / "tools/build/kernel-release.py"


class KernelReleaseCliTests(unittest.TestCase):
    def invoke(self, *args):
        with tempfile.TemporaryDirectory() as cwd:
            return subprocess.run(
                [sys.executable, "-B", CLI, *args], cwd=cwd, capture_output=True, text=True,
            )

    def test_cli_from_external_working_directory(self):
        result = self.invoke("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        for command in ("pack", "fetch-local", "fetch-candidate", "audit-tag", "promote"):
            self.assertIn(command, result.stdout)

    def test_malformed_tag_is_rejected_locally(self):
        result = self.invoke("audit-tag", "invalid", "--repo", "owner/repo", "--source-repo", "owner/repo")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Require an exact promoted Umi kernel tag", result.stderr)

    def test_unsupported_version_is_rejected_locally(self):
        result = self.invoke("query", "--version", "invalid", "--repo", "owner/repo", "--source-repo", "owner/repo")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Select auto or a concrete", result.stderr)
