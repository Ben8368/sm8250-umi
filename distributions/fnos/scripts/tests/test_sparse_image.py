# SPDX-License-Identifier: GPL-2.0-only
"""Check sparse conversion wrapper behavior with a synthetic converter."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "make-sparse-image.sh"


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux shell fixture")
class SparseImageTests(unittest.TestCase):
    def test_hash_can_be_deferred_to_publisher(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            converter = root / "img2simg"
            converter.write_text("#!/bin/bash\nprintf '\\x3a\\xff\\x26\\xeddata' > \"$2\"\n")
            converter.chmod(0o755)
            raw = root / "root.img"
            raw.touch()
            env = dict(os.environ, PATH=f"{root}:{os.environ['PATH']}")
            for defer in (False, True):
                output = root / f"{defer}.simg"
                result = subprocess.run(
                    ["bash", SCRIPT, raw, output], check=True, text=True, capture_output=True,
                    env=dict(env, UMI_SPARSE_SKIP_HASH=str(int(defer))))
                digest = hashlib.sha256(output.read_bytes()).hexdigest()
                self.assertEqual(f"sha256={digest}" in result.stdout, not defer)
            self.assertEqual((root / "False.simg").read_bytes(), (root / "True.simg").read_bytes())


if __name__ == "__main__":
    unittest.main()
