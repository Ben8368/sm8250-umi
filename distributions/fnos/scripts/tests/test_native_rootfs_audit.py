# SPDX-License-Identifier: GPL-2.0-only
"""Read-only image checks with a synthetic guest and no device access."""
from contextlib import nullcontext
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import native_rootfs_audit as audit


class ImageAuditTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.kernel = Path(directory.name)
        release = self.kernel / "include/config/kernel.release"
        release.parent.mkdir(parents=True)
        release.write_text("test-csot")
        self.guest = Mock()
        self.guest.list_devices.return_value = ["/dev/sda"]
        self.guest.blkid.return_value = {"UUID": "expected"}
        self.guest.is_symlink.return_value = False
        self.guest.is_dir.return_value = True
        self.guest.exists.return_value = False
        self.enterContext(patch.object(audit, "open_disk", return_value=nullcontext((self.guest, None))))
        for validator in ("verify_network_image", "verify_ffmpeg", "verify_layout"):
            self.enterContext(patch.object(audit, validator))

    def test_wrong_uuid_rejected_before_mount(self):
        with self.assertRaisesRegex(ValueError, "filesystem UUID mismatch"):
            audit.verify("fixture.img", self.kernel, "different")
        self.guest.mount_options.assert_not_called()

    def test_reject_symlinked_mountpoint_and_unmount(self):
        self.guest.is_symlink.side_effect = lambda path: path == "/sys"
        with self.assertRaisesRegex(ValueError, "mountpoint: /sys"):
            audit.verify("fixture.img", self.kernel, "expected")
        self.guest.mount_options.assert_called_once_with("ro", "/dev/sda", "/")
        self.guest.umount_all.assert_called_once_with()

    def test_reject_mismatched_iso_before_module_export(self):
        source = dict(audit.locked_iso_rootfs_source(), iso_sha256="wrong")
        self.guest.cat.return_value = json.dumps({"root_uuid": "expected", "userland_source": source})
        with self.assertRaisesRegex(ValueError, "userland source"):
            audit.verify("fixture.img", self.kernel, "expected")
        self.guest.tar_out.assert_not_called()
        self.guest.umount_all.assert_called_once_with()
