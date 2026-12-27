# SPDX-License-Identifier: GPL-2.0-only
"""Build and verify the two subvolumes used by the pinned donor's tmpfiles."""
from pathlib import Path
import stat
import subprocess
import sys

from native_rootfs_paths import inside, replace_file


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
    for path, (name, rule) in SUBVOLUMES.items():
        vendor = guest.cat(f"/usr/lib/tmpfiles.d/{name}")
        expected = _directory_rule_override(vendor, rule, path)
        if guest.cat(f"/etc/tmpfiles.d/{name}") != expected:
            raise ValueError(f"Native tmpfiles quota workaround is missing or changed: {path}")


def _directory_rule_override(contents, rule, path):
    lines = contents.splitlines(keepends=True)
    matches = [index for index, line in enumerate(lines)
               if line.rstrip("\r\n").split() == rule.split()]
    if len(matches) != 1 or rule.split()[0] != "Q":
        raise ValueError(f"Donor tmpfiles rule changed: {path}")
    index = matches[0]
    offset = lines[index].index("Q")
    lines[index] = lines[index][:offset] + "d" + lines[index][offset + 1:]
    return "".join(lines)


def prepare_subvolumes(root):
    for name in ("var", "var/lib"):
        directory = root / name
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError("Donor /var/lib layout changed")
    etc = inside(root, "etc")
    if etc.is_symlink() or not etc.is_dir():
        raise ValueError("Donor /etc layout changed")
    etc_tmpfiles = inside(root, "etc/tmpfiles.d")
    if etc_tmpfiles.is_symlink() or (etc_tmpfiles.exists() and not etc_tmpfiles.is_dir()):
        raise ValueError("Donor /etc/tmpfiles.d layout changed")
    etc_tmpfiles.mkdir(mode=0o755, exist_ok=True)
    for path, (name, rule) in SUBVOLUMES.items():
        overrides = (inside(root, prefix + "/tmpfiles.d") / name
                     for prefix in ("run", "usr/local/lib"))
        target = root / path[1:]
        override = etc_tmpfiles / name
        if any(entry.is_symlink() or entry.exists() for entry in (target, *overrides)):
            raise ValueError(f"Donor tmpfiles path or rule overridden: {path}")
        rules = inside(root, f"usr/lib/tmpfiles.d/{name}")
        if rules.is_symlink():
            raise ValueError(f"Donor tmpfiles rule changed: {path}")
        replacement = _directory_rule_override(rules.read_text(), rule, path)
        if override.is_symlink() or (override.exists() and
                                     (not override.is_file() or override.read_text() != replacement)):
            raise ValueError(f"Donor tmpfiles path or rule overridden: {path}")
        if not override.exists():
            replace_file(override, replacement)
        override.chmod(0o644)
    # Keep the vendor's subvolume layout but avoid systemd 252's broken Q ioctl.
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
