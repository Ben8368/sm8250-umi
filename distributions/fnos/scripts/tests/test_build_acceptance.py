# SPDX-License-Identifier: GPL-2.0-only
"""Exercise scheduling through the acceptance wrapper without building."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "build-acceptance.sh"


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux shell fixture")
class AcceptanceSchedulingTests(unittest.TestCase):
    def test_validates_and_forwards_scheduling(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs = root / "inputs"
            inputs.mkdir()
            for name in ("trimfs.tgz", "firmware.tar", "boot-donor.img"):
                (inputs / name).touch()
            (inputs / "firmware.sha256").write_text("a" * 64)
            handoff = root / "handoff.tsv"
            handoff.write_text(f"owner/repo\tmain\t{'b' * 40}\tcsot\t1\t1\t{'c' * 64}\n")
            for name, body in {
                "sha256sum": "exit 0",
                "bash": 'printf "mode=%s\\n" "$UMI_PARALLEL_ASSEMBLY"',
                "sudo": 'printf "arg=%s\\n" "$@"',
            }.items():
                command = root / name
                command.write_text(f"#!/bin/sh\n{body}\n")
                command.chmod(0o755)
            env = dict(os.environ, PATH=f"{root}:{os.environ['PATH']}", GH_TOKEN="fixture",
                       FNOS_PYTHON="/bin/true", FNOS_OFFLINE="0")
            for mode in ("0", "1"):
                result = subprocess.run(["/bin/bash", SCRIPT, handoff, inputs, root / "output"],
                                        env=dict(env, UMI_PARALLEL_ASSEMBLY=mode), text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                if os.geteuid() == 0:
                    self.assertIn(f"mode={mode}", result.stdout)
                else:
                    self.assertIn(f"arg=UMI_PARALLEL_ASSEMBLY={mode}\n", result.stdout)
                    self.assertIn("arg=--preserve-env=GH_TOKEN\n", result.stdout)
            result = subprocess.run(["/bin/bash", SCRIPT, handoff, inputs, root / "output"],
                                    env=dict(env, UMI_PARALLEL_ASSEMBLY="invalid"), text=True, capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("must be 0 or 1", result.stderr)
