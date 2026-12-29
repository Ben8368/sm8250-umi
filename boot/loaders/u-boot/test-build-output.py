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
    @unittest.skipUnless(shutil.which("bash") and os.name == "posix", "requires bash")
    def test_broken_system_falls_back_once_to_verified_recovery(self):
        env = {}
        for name in ("efi-slots", "efi-trial", "efi-recovery"):
            for line in BUILD.with_name(name + ".env").read_text().splitlines():
                if line and not line.startswith("#"):
                    key, value = line.split("=", 1)
                    env["umi_stable" if name == "efi-slots" and key == "umi_auto" else key] = value
        script = r"""
        run() { eval "${!1}"; }
        umi_scan='echo scan'
        umi_slot() { echo "$1"; [[ $1 = "$valid" ]]; }
        umi_check=true
        umi_efi_start='echo system; exit 0'
        umi_recovery() { echo verify; [[ $valid != corrupt ]]; }
        umi_recovery_args=true
        bootefi() { echo recovery; }
        run umi_default
        """
        for valid, expected in {
            "current": ["scan", "trial", "current", "system"],
            "previous": ["scan", "trial", "current", "previous", "system"],
            "missing": ["scan", "trial", "current", "previous", "scan", "verify", "recovery"],
            "corrupt": ["scan", "trial", "current", "previous", "scan", "verify"],
        }.items():
            result = subprocess.run(["bash", "-c", script], capture_output=True, text=True,
                                    env=dict(os.environ, **env, valid=valid), timeout=5)
            self.assertEqual(result.returncode, int(valid == "corrupt"), result.stderr)
            self.assertEqual([s for s in result.stdout.splitlines() if not s.startswith("Umi:")],
                             expected)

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
