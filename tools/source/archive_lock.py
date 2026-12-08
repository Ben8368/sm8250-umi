#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read reviewed archive locks and verify staged bytes, without network access."""
import argparse
import hashlib
from pathlib import Path
import re
import tomllib

ROOT = Path(__file__).resolve().parents[2]
LOCKS = {
    "openzfs": "tools/build/openzfs-source.lock",
    "ffmpeg": "devices/xiaomi/umi/userspace/ffmpeg/source.lock",
}
FIELDS = {"version", "upstream", "reviewed_tag", "revision", "archive", "url", "sha256"}


def read_lock(component, root=ROOT):
    path = root / LOCKS[component]
    with path.open("rb") as stream:
        lock = tomllib.load(stream)
    if lock.keys() != FIELDS or not all(isinstance(value, str) for value in lock.values()):
        raise ValueError(f"{component}: invalid archive lock fields")
    tag, revision = lock["version"], lock["revision"]
    if tag != lock["reviewed_tag"]:
        raise ValueError(f"{component}: candidate tag has not been source-reviewed")
    if not re.fullmatch(r"[0-9a-f]{40}", revision) or not re.fullmatch(r"[0-9a-f]{64}", lock["sha256"]):
        raise ValueError(f"{component}: invalid revision or SHA-256")
    if component == "openzfs":
        if not re.fullmatch(r"zfs-[0-9]+\.[0-9]+\.[0-9]+", tag):
            raise ValueError("openzfs: expected stable release tag")
        upstream = "openzfs/zfs"
        archive = f"{tag}.tar.gz"
        url = f"https://github.com/{upstream}/releases/download/{tag}/{archive}"
    else:
        if not re.fullmatch(r"n[0-9]+\.[0-9]+(?:\.[0-9]+)?", tag):
            raise ValueError("ffmpeg: expected stable release tag")
        upstream = "FFmpeg/FFmpeg"
        archive = f"FFmpeg-{revision}.tar.gz"
        url = f"https://codeload.github.com/{upstream}/tar.gz/{revision}"
    if (lock["upstream"], lock["archive"], lock["url"]) != (upstream, archive, url):
        raise ValueError(f"{component}: upstream, archive or URL disagrees with the source lock")
    return lock


def verify_archive(component, path, lock):
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != lock["sha256"]:
        raise ValueError(f"{component}: archive SHA-256 mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("component", choices=LOCKS)
    parser.add_argument("--archive", type=Path, help="verify staged archive before printing metadata")
    parser.add_argument("fields", nargs="*", metavar="FIELD")
    args = parser.parse_intermixed_args()
    if set(args.fields) - FIELDS:
        parser.error("unknown archive lock field")
    try:
        lock = read_lock(args.component)
        if args.archive is not None:
            verify_archive(args.component, args.archive, lock)
        if args.fields:
            print("\t".join(lock[field] for field in args.fields))
    except (OSError, ValueError) as error:
        parser.exit(1, f"archive lock: {error}\n")


if __name__ == "__main__":
    main()
