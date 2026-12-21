# SPDX-License-Identifier: GPL-2.0-only
"""Build and verify the two subvolumes used by the pinned donor's tmpfiles."""
from pathlib import Path
import stat
import subprocess
import sys

from native_rootfs_paths import inside


TOP_LEVEL_ID = 5
SUBVOLUMES = {
    "/var/lib/machines": ("systemd-nspawn.conf", "Q /var/lib/machines 0700 - - -"),
    "/var/lib/portables": ("portables.conf", "Q /var/lib/portables 0700"),
}


def verify_layout(guest):
    volumes = guest.btrfs_subvolume_list("/")
    expected = {(path[1:], TOP_LEVEL_ID) for path in SUBVOLUMES}
    actual = {(entry["btrfssubvolume_path"], entry["btrfssubvolume_top_level_id"]) for entry in volumes}
    if (guest.btrfs_subvolume_get_default("/") != TOP_LEVEL_ID or
            len(volumes) != len(expected) or actual != expected):
        raise ValueError("Unexpected native RootFS Btrfs subvolume layout")
    for path in SUBVOLUMES:
        if guest.btrfs_subvolume_show(path).get("Flags") not in ("", "-"):
            raise ValueError(f"Unexpected native RootFS subvolume flags: {path}")
        meta = guest.lstatns(path)
        if (meta["st_mode"] != (stat.S_IFDIR | 0o700) or meta["st_uid"] != 0 or
                meta["st_gid"] != 0 or guest.ls(path)):
            raise ValueError(f"Native RootFS subvolume is not an empty root-owned 0700 directory: {path}")


def prepare_subvolumes(root):
    for name in ("var", "var/lib"):
        directory = root / name
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError("Donor /var/lib layout changed")
    for path, (name, rule) in SUBVOLUMES.items():
        overrides = (inside(root, prefix + "/tmpfiles.d") / name
                     for prefix in ("etc", "run", "usr/local/lib"))
        target = root / path[1:]
        if any(entry.is_symlink() or entry.exists() for entry in (target, *overrides)):
            raise ValueError(f"Donor tmpfiles path or rule overridden: {path}")
        rules = inside(root, f"usr/lib/tmpfiles.d/{name}")
        if rules.is_symlink() or rule.split() not in [line.split() for line in rules.read_text().splitlines()]:
            raise ValueError(f"Donor tmpfiles rule changed: {path}")
    # Avoid systemd 252 creating qgroups via an O_PATH fd (issue #25468).
    options = []
    for path in SUBVOLUMES:
        target = root / path[1:]
        target.mkdir(mode=0o700)
        target.chmod(0o700)
        options.extend(["--subvol", "rw:" + path[1:]])
    return options


def mkfs_native(root, uuid, image):
    if root == Path("/") or root.is_symlink() or image.is_symlink() or not image.is_file():
        raise ValueError("Use private staging and an unpublished raw image")
    options = prepare_subvolumes(root)
    subprocess.run(["mkfs.btrfs", "--quiet", "--uuid", uuid, "--rootdir", root,
                    *options, image], check=True)


if __name__ == "__main__":
    mkfs_native(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))
