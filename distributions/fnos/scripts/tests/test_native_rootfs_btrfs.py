# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the native tmpfiles workaround on an actual Btrfs image."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from base_image import open_disk
from native_rootfs_btrfs import SUBVOLUMES, seed_subvolumes, verify_layout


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
            with image.open("wb") as stream:
                stream.truncate(256 * 1024 * 1024)
            subprocess.run(["mkfs.btrfs", "--quiet", "--uuid", UUID, "--rootdir", root, image], check=True)
            seed_subvolumes(image, UUID)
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
            with self.assertRaisesRegex(ValueError, "fresh Btrfs root"):
                seed_subvolumes(image, UUID)
