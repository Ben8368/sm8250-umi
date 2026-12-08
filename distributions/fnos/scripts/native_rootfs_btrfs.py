# SPDX-License-Identifier: GPL-2.0-only
"""Build and verify the two subvolumes used by the pinned donor's tmpfiles."""
from contextlib import closing
import stat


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
        meta = guest.lstatns(path)
        if (meta["st_mode"] != (stat.S_IFDIR | 0o700) or meta["st_uid"] != 0 or
                meta["st_gid"] != 0 or guest.ls(path)):
            raise ValueError(f"Native RootFS subvolume is not an empty root-owned 0700 directory: {path}")


def seed_subvolumes(image, uuid):
    """Initialize an unpublished mkfs image, not a donor or existing rootfs."""
    if image.is_symlink() or not image.is_file():
        raise ValueError("Subvolume creation requires an unpublished raw RootFS image file")
    import guestfs

    with closing(guestfs.GuestFS(python_return_dict=True)) as guest:
        guest.add_drive_opts(str(image), readonly=False, format="raw")
        guest.launch()
        disk, = guest.list_devices()
        identity = guest.blkid(disk)
        if identity.get("TYPE") != "btrfs" or identity.get("UUID") != uuid:
            raise ValueError("Subvolume creation requires the newly built Btrfs RootFS UUID")
        guest.mount_options(f"rw,subvolid={TOP_LEVEL_ID}", disk, "/")
        try:
            if guest.btrfs_subvolume_get_default("/") != TOP_LEVEL_ID or guest.btrfs_subvolume_list("/"):
                raise ValueError("Expected a fresh Btrfs root with no subvolumes")
            if any(guest.is_symlink(path) or not guest.is_dir(path) for path in ("/var", "/var/lib")):
                raise ValueError("Donor /var/lib layout changed")
            for path, (name, rule) in SUBVOLUMES.items():
                overrides = (f"/{prefix}/tmpfiles.d/{name}" for prefix in ("etc", "run", "usr/local/lib"))
                if any(guest.is_symlink(entry) or guest.exists(entry) for entry in (path, *overrides)):
                    raise ValueError(f"Donor tmpfiles path or rule overridden: {path}")
                rules = guest.cat(f"/usr/lib/tmpfiles.d/{name}").splitlines()
                if rule.split() not in [line.split() for line in rules]:
                    raise ValueError(f"Donor tmpfiles rule changed: {path}")
            # systemd 252 attempts the qgroup ioctl on an O_PATH fd only on
            # creation (upstream issue #25468). Prepare the same subvolumes
            # without enabling quotas or overriding the donor tmpfiles rules.
            for path in SUBVOLUMES:
                guest.btrfs_subvolume_create(path)
                guest.chmod(0o700, path)
                guest.chown(0, 0, path)
            verify_layout(guest)
        finally:
            guest.umount_all()
        guest.shutdown()
