# SPDX-License-Identifier: GPL-2.0-only
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

PROOF = runpy.run_path(str(Path(__file__).resolve().parents[2] / "device/umi-volume-proof.py"))
CAPTURE = PROOF["capture"]


@unittest.skipUnless(hasattr(os, "listxattr") and os.name == "posix", "requires Linux xattrs")
class VolumeProofTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.testdir = self.root / "umi-reinstall-fixture"
        self.testdir.mkdir()
        self.file = self.testdir / "sample"
        self.file.write_bytes(b"hello")
        identity = patch.dict(CAPTURE.__globals__, volume_identity=lambda _: {"uuid": "id"})
        identity.start()
        self.addCleanup(identity.stop)

    def capture(self, name="sample"):
        return CAPTURE(self.root, self.testdir.name, [name])

    def test_volume_file_owner_permissions_and_xattrs(self):
        self.file.chmod(0o600)
        a = self.capture()
        self.assertEqual(a, self.capture())
        self.file.chmod(0o640)
        b = self.capture()
        self.assertNotEqual(a, b)
        self.file.write_bytes(b"world")
        c = self.capture()
        self.assertNotEqual(b, c)
        os.setxattr(self.file, "user.umi", b"hidden")
        d = self.capture()
        self.assertNotEqual(c, d)
        self.assertNotIn("hidden", str(d))

    def test_no_empty_files_links_or_directory_traversal(self):
        for name in ("../other", "nested/file", "/absolute", "."):
            with self.assertRaises(ValueError):
                self.capture(name)
        (self.testdir / "symlink").symlink_to(self.file)
        with self.assertRaises(OSError):
            self.capture("symlink")
        self.file.write_bytes(b"")
        with self.assertRaises(ValueError):
            self.capture()

    def test_change_of_volume_is_rejected(self):
        from unittest.mock import Mock
        with patch.dict(CAPTURE.__globals__, volume_identity=Mock(side_effect=["a", "b"])):
            with self.assertRaisesRegex(ValueError, "volume changed"):
                self.capture()
