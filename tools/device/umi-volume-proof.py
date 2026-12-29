#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read only a dedicated test directory on a mounted Linux data volume."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys


def output(*args):
    return subprocess.check_output(args, text=True, timeout=10).strip()


def volume_identity(mount):
    fields = json.loads(output("findmnt", "-J", "-o", "TARGET,SOURCE,FSTYPE,UUID,FSROOT",
                               "--mountpoint", str(mount)))["filesystems"]
    if len(fields) != 1 or fields[0]["target"] != str(mount) or mount == Path("/"):
        raise ValueError("require a single non-root data mount")
    row = fields[0]
    if row["fstype"] == "zfs":
        dataset = row["source"]
        guid = output("zfs", "get", "-Hp", "-o", "value", "guid", dataset)
        pool = output("zpool", "list", "-Hp", "-o", "guid", dataset.split("/")[0])
        if not guid.isdecimal() or not pool.isdecimal():
            raise ValueError("missing ZFS identity")
        return {"type": "zfs", "pool": pool, "dataset": guid}
    if not row["uuid"] or row["fstype"] not in ("btrfs", "ext4", "xfs"):
        raise ValueError("unidentified data volume")
    return {"type": row["fstype"], "uuid": row["uuid"], "root": row["fsroot"]}


def metadata(fd):
    info = os.fstat(fd)
    attributes = {name: hashlib.sha256(os.getxattr(fd, name)).hexdigest()
                  for name in sorted(os.listxattr(fd))}
    return {"uid": info.st_uid, "gid": info.st_gid, "mode": stat.S_IMODE(info.st_mode),
            "xattrs": attributes}


def capture(mount, directory, names):
    if (not directory.startswith("umi-reinstall-") or not names or len(set(names)) != len(names)
            or any(not x or "/" in x or x in (".", "..") for x in (directory, *names))):
        raise ValueError("expected distinct plain file names within a test directory")
    identity = volume_identity(mount)
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
    parent = os.open(mount / directory, flags | os.O_DIRECTORY)
    try:
        if os.fstat(parent).st_dev != mount.stat().st_dev or os.path.ismount(mount / directory):
            raise ValueError("test directory is outside the volume")
        result = {"volume": identity, "directory": directory, "metadata": metadata(parent),
                  "files": {}}
        for name in names:
            fd = os.open(name, flags | os.O_NONBLOCK, dir_fd=parent)
            with os.fdopen(fd, "rb") as file:
                info = os.fstat(fd)
                if (not stat.S_ISREG(info.st_mode) or info.st_dev != os.fstat(parent).st_dev
                        or not info.st_size or info.st_nlink != 1):
                    raise ValueError("expected a nonempty regular test file with one link")
                item = metadata(fd)
                digest = hashlib.file_digest(file, "sha256").hexdigest()
                after = os.fstat(fd)
                if (info.st_size, info.st_ctime_ns) != (after.st_size, after.st_ctime_ns):
                    raise ValueError("file changed during capture")
                result["files"][name] = dict(item, bytes=info.st_size, sha256=digest)
    finally:
        os.close(parent)
    if volume_identity(mount) != identity:
        raise ValueError("volume changed during capture")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mount", type=Path)
    parser.add_argument("directory")
    parser.add_argument("names", nargs="+")
    parser.add_argument("--compare", type=Path, help="prior JSON captured off the system partition")
    args = parser.parse_args()
    result = capture(args.mount.resolve(strict=True), args.directory, args.names)
    print(json.dumps(result, sort_keys=True))
    if args.compare and json.loads(args.compare.read_text()) != result:
        sys.exit("volume identity, file contents or permissions changed")


if __name__ == "__main__":
    main()
