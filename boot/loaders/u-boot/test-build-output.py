#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0+
"""Check output directory creation before U-Boot input verification."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

BUILD = Path(__file__).resolve().with_name("build.sh")


@unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "requires Linux shell tools")
class BuildOutputTest(unittest.TestCase):
    def test_create_parent_and_preserve_existing_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            invalid = root / "invalid"
            invalid.write_bytes(b"not a pinned input")
            output = root / "new" / "nested" / "build"
            command = ["bash", str(BUILD), str(invalid), str(invalid), str(invalid), str(output)]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(output.is_dir())
            self.assertIn("FAILED", result.stdout)
            marker = output / "keep"
            marker.write_bytes(b"existing build")
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(marker.read_bytes(), b"existing build")
            self.assertNotIn("FAILED", result.stdout)


if __name__ == "__main__":
    unittest.main()
