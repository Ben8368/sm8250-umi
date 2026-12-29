#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare verified fnOS install inputs in a new directory. Never writes block devices."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/source"))
from fnos_iso import extract_archive_stream
from stage_fnos_userland import read_lock
from recovery_layout import plan_layout


def prepare(iso, layout, output, lock):
    plan = plan_layout(layout)
    with iso.open("rb") as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size != lock["bytes"]:
            raise ValueError("ISO must be a regular file with the locked size")
        if hashlib.file_digest(source, "sha256").hexdigest() != lock["sha256"]:
            raise ValueError("ISO SHA-256 differs from the lock")
        source.seek(0)
        output.mkdir()  # Never overwrite an existing staging directory.
        archive = output / "trimfs.tgz"
        manifest = output / "install-plan.json"
        try:
            size, digest = extract_archive_stream(
                source, archive, info.st_size, lock["trimfs_bytes"], lock["trimfs_sha256"])
            result = {
                "version": lock["version"], "iso_sha256": lock["sha256"],
                "archive": {"name": archive.name, "bytes": size, "sha256": digest},
                "layout": plan,
            }
            manifest.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        except BaseException:
            manifest.unlink(missing_ok=True)
            archive.unlink(missing_ok=True)
            output.rmdir()
            raise
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path, help="local official ISO file")
    parser.add_argument("layout", type=Path, help="sfdisk --json capture of the main LUN")
    parser.add_argument("output", type=Path, help="new staging directory")
    args = parser.parse_args()
    try:
        layout = json.loads(args.layout.read_text(encoding="utf-8"))
        result = prepare(args.iso, layout, args.output, read_lock())
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Preparation failed: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
