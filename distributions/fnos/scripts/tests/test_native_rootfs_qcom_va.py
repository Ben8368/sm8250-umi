# SPDX-License-Identifier: GPL-2.0-only
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import native_rootfs_qcom_va as va


class Guest:
    def __init__(self, root):
        self.root = root

    def is_symlink(self, path):
        return (self.root / path.lstrip("/")).is_symlink()

    def readlink(self, path):
        return str((self.root / path.lstrip("/")).readlink())

    def checksum(self, algorithm, path):
        return hashlib.new(algorithm, (self.root / path.lstrip("/")).read_bytes()).hexdigest()


class QcomVaTests(unittest.TestCase):
    def test_iris_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            kernel = Path(tmp)
            config = kernel / ".config"
            config.write_text("# CONFIG_VIDEO_QCOM_IRIS is not set\n")
            self.assertFalse(va.iris_enabled(kernel))
            config.write_text("CONFIG_VIDEO_QCOM_IRIS=m\n")
            self.assertTrue(va.iris_enabled(kernel))

    @unittest.skipIf(os.name == "nt", "Linux staging requires POSIX symlink permissions")
    def test_install_and_verify(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            build = root / "build"
            stage = root / "stage"
            build.mkdir()
            stage.mkdir()
            driver = b"\x7fELF\x02\x01" + bytes(12) + b"\xb7\x00" + bytes(44)
            (build / "qcom_drv_video.so").write_bytes(driver)
            # The real license is pinned, so use its digest in a test-only manifest.
            license_bytes = b"test license"
            (build / "LICENSE").write_bytes(license_bytes)
            sha = lambda b: hashlib.sha256(b).hexdigest()
            manifest = {"version": va.VERSION, "source_sha256": va.SOURCE_SHA256,
                        "patch_sha256": va.PATCH_SHA256, "gpu_copy": True,
                        "vulkan_vpp": True, "cdsp_vpp": False,
                        "compiler": "test", "meson": "test", "dependencies": {"libva": "test"},
                        "abi": ["GLIBC_2.34"],
                        "files": {"qcom_drv_video.so": sha(driver), "LICENSE": sha(license_bytes)}}
            (build / "build.json").write_text(json.dumps(manifest))
            from unittest.mock import patch
            with patch.object(va, "LICENSE_SHA256", sha(license_bytes)):
                policy = va.install_qcom_va(stage, build)
                va.verify_qcom_va(Guest(stage), policy, True)
                with self.assertRaises(ValueError):
                    va.install_qcom_va(stage, build)
                (stage / va.DRIVER).write_bytes(b"corrupt")
                with self.assertRaises(ValueError):
                    va.verify_qcom_va(Guest(stage), policy, True)

    def test_reject_missing_policy_and_non_iris_install(self):
        with self.assertRaises(ValueError):
            va.verify_qcom_va(None, None, True)
        with self.assertRaises(ValueError):
            va.verify_qcom_va(None, {}, False)
        va.verify_qcom_va(None, None, False)


if __name__ == "__main__":
    unittest.main()
