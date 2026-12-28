# SPDX-License-Identifier: GPL-2.0-only
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "distributions/fnos/recovery"))
from kernel_slot import collect


class KernelSlotTests(unittest.TestCase):
    def test_collect_and_reject_mismatched_release(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            kernel = root / "kernel"
            for path, data in {
                "include/config/kernel.release": b"7.3.11-csot-sm8250\n",
                "kernel-source.tsv": b"7.3.11\t" + b"a" * 40 + b"\n",
                "arch/arm64/boot/Image": b"Linux version 7.3.11-csot-sm8250 ",
                "boot-csot.dtb": b"dtb", ".config": b"config",
                "staged-source.sha256": b"source list",
            }.items():
                target = kernel / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            initrd = root / "initrd"
            initrd.write_bytes(b"initrd")
            result = collect(kernel, initrd, root / "slot")
            self.assertEqual(result["linux_commit"], "a" * 40)
            self.assertEqual(result["config_sha256"], hashlib.sha256(b"config").hexdigest())
            self.assertEqual(json.loads((root / "slot/boot.json").read_text()), result)
            (kernel / "kernel-source.tsv").write_text("7.3.10\t" + "a" * 40)
            with self.assertRaisesRegex(ValueError, "disagree"):
                collect(kernel, initrd, root / "other")
            self.assertFalse((root / "other").exists())
