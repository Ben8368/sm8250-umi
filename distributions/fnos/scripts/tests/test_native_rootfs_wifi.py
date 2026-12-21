# SPDX-License-Identifier: GPL-2.0-only
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import native_rootfs_wifi as wifi


class WifiFirmwareTests(unittest.TestCase):
    def test_install_and_reject_corrupt_offline_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            inputs = Path(tmp) / "inputs"
            inputs.mkdir()
            (root / "etc/umi-build").mkdir(parents=True)
            contents = {name: name.encode() for name in wifi.FILES}
            hashes = {name: hashlib.sha256(data).hexdigest() for name, data in contents.items()}
            for name, data in contents.items():
                (inputs / name).write_bytes(data)
            with patch.dict(os.environ, {"UMI_QCA6390_FIRMWARE_DIR": str(inputs), "FNOS_OFFLINE": "1"}), \
                    patch.object(wifi, "FILES", hashes):
                record = wifi.install_wifi(root)
                self.assertEqual(json.loads((root / "etc/umi-build/qca6390-wifi.json").read_text()), record)
                for name in ("amss.bin", "m3.bin", "board-2.bin"):
                    self.assertEqual((root / wifi.FIRMWARE_DIR / name).read_bytes(), contents[name])
                (inputs / "amss.bin").write_bytes(b"corrupt")
                with self.assertRaisesRegex(ValueError, "digest mismatch"):
                    wifi.read_inputs()

    def test_offline_requires_local_inputs(self):
        with patch.dict(os.environ, {"FNOS_OFFLINE": "1"}, clear=True):
            with self.assertRaisesRegex(ValueError, "Offline builds require"):
                wifi.read_inputs()


if __name__ == "__main__":
    unittest.main()
