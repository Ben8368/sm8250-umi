#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0+
"""Check U-Boot output creation and compiled Recovery startup validation."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from image import check_payload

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


class RecoveryEnvironmentTest(unittest.TestCase):
    def test_recovery_startup_matches_compiled_environment(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = Path(tmp) / "umi.env"
            header = bytes(56) + b"ARMd"
            recovery = b"umi_recovery_boot=run umi_scan && umi_recovery"
            serial = [b"bootdelay=-2", b"bootcmd=run serial_gadget", recovery]
            menu = [b"bootcmd=if umi_menu; then true; fi", recovery]
            for lines, expected_menu in ((serial, False), (menu, True)):
                env.write_bytes(b"\n".join(lines) + b"\n")
                self.assertEqual(check_payload(header + b"\0".join(lines) + b"\0",
                                               recovery_env=env), expected_menu)
                with self.assertRaisesRegex(ValueError, "compiled|environment"):
                    check_payload(header, recovery_env=env)

            mixed = [*serial, menu[0]]
            env.write_bytes(b"\n".join(mixed) + b"\n")
            with self.assertRaisesRegex(ValueError, "startup"):
                check_payload(header + b"\0".join(mixed) + b"\0", recovery_env=env)


if __name__ == "__main__":
    unittest.main()
