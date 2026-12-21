# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the native tmpfiles workaround on an actual Btrfs image."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from base_image import open_disk
from native_rootfs_btrfs import SUBVOLUMES, prepare_subvolumes, verify_layout


UUID = "32c2acb8-5a2a-49f8-a1c0-abf643049812"


class BtrfsLayoutTests(unittest.TestCase):
    def test_pinned_tmpfiles_paths_are_seeded_without_changing_root_or_quotas(self):
        with tempfile.TemporaryDirectory() as scratch:
            work = Path(scratch)
            root = work / "staged"
            (root / "var/lib").mkdir(parents=True)
            rules = root / "usr/lib/tmpfiles.d"
            rules.mkdir(parents=True)
            for name, rule in SUBVOLUMES.values():
                (rules / name).write_text(rule + "\n", encoding="ascii")
            image = work / "rootfs.img"
            script = Path(__file__).resolve().parents[1] / "assemble-rootfs.sh"
            subprocess.run(["bash", script, root, "btrfs", UUID, image], check=True,
                           env={**os.environ, "UMI_NATIVE_BTRFS": "1"})
            with open_disk(image) as (guest, _):
                disk, = guest.list_devices()
                self.assertEqual(guest.blkid(disk)["UUID"], UUID)
                guest.mount_options("ro", disk, "/")
                verify_layout(guest)
                self.assertEqual(guest.btrfs_subvolume_get_default("/"), 5)
                self.assertEqual({item["btrfssubvolume_path"] for item in guest.btrfs_subvolume_list("/")},
                                 {"var/lib/machines", "var/lib/portables"})
                with self.assertRaisesRegex(RuntimeError, "quotas not enabled"):
                    guest.btrfs_qgroup_show("/")
            with self.assertRaisesRegex(ValueError, "overridden"):
                prepare_subvolumes(root)

    def test_invalid_tmpfiles_rules_and_overrides_fail_before_creation(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            (root / "var/lib").mkdir(parents=True)
            rules = root / "usr/lib/tmpfiles.d"
            rules.mkdir(parents=True)
            for name, rule in SUBVOLUMES.values():
                (rules / name).write_text(rule + "\n")
            override = root / "etc/tmpfiles.d/portables.conf"
            override.parent.mkdir(parents=True)
            override.symlink_to("dangling")
            with self.assertRaisesRegex(ValueError, "overridden"):
                prepare_subvolumes(root)
            override.unlink()
            (rules / "portables.conf").write_text("Q /var/lib/portables 0755\n")
            with self.assertRaisesRegex(ValueError, "rule changed"):
                prepare_subvolumes(root)
            self.assertEqual(list((root / "var/lib").iterdir()), [])
            (root / "var/lib").rmdir()
            (root / "var/lib").symlink_to("../usr/lib")
            with self.assertRaisesRegex(ValueError, "layout changed"):
                prepare_subvolumes(root)
