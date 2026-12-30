#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Assemble a private Recovery install image from the locked official ISO."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from uuid import uuid4

from prepare import read_lock, stage_iso
from recovery_layout import SECTOR_BYTES, SYSTEM_BYTES

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def script(name, *args):
    return subprocess.run([sys.executable, "-B", SCRIPTS / name, *args], check=True)


def project_source():
    command = ["git", "-C", SCRIPTS]
    return {
        "commit": subprocess.check_output([*command, "rev-parse", "HEAD"], text=True).strip(),
        "dirty": bool(subprocess.check_output([*command, "status", "--porcelain"])),
        "builder_sha256": sha(Path(__file__)),
    }


def assemble(args, scratch):
    project = project_source()
    archive = scratch / "trimfs.tgz"
    lock = read_lock()
    source = stage_iso(args.iso, archive, lock)
    official, trial = args.official, args.trial
    if args.build_bsp:
        linux, reference = official, trial
        official, trial = scratch / "official", scratch / "trial"
        script("build-umi-official.py", archive, linux, reference, official,
               "--firmware-archive", args.firmware, "--firmware-sha256", args.firmware_sha256)
        script("prepare-umi-trial.py", linux, trial)
    audit = json.loads((official / "audit.json").read_text(encoding="utf-8"))
    if audit.get("trimfs_sha256") != lock["trimfs_sha256"]:
        raise ValueError("c1193 adaptation was not built from the locked ISO archive")

    root = scratch / "root"
    uuid = str(uuid4())
    overrides = []
    for flag, value in (("--raid-glibc", args.raid_glibc), ("--bluez-deb", args.bluez_deb),
                        ("--regdb-deb", args.regdb_deb)):
        if value is not None:
            overrides.extend((flag, value))
    script("native-rootfs.py", "prepare", root, archive, args.firmware,
           args.firmware_sha256, uuid, *overrides)
    slot = scratch / "initial-slot"
    shutil.copytree(official / "slot", slot, symlinks=True)
    metadata = slot / "boot.json"
    if metadata.is_symlink() or (slot / "umi.dtb").is_symlink():
        raise ValueError("c1193 slot metadata and DTB must be regular files")
    record = json.loads(metadata.read_text(encoding="utf-8"))
    if sha(slot / "umi.dtb") != record["files"]["umi.dtb"]["sha256"]:
        raise ValueError("c1193 DTB differs from its slot manifest")
    record["root_uuid"] = uuid
    metadata.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    script("install-umi-uboot-trial-rootfs.py", root, official, slot, trial, uuid)

    image = scratch / "rootfs.img"
    subprocess.run(["bash", SCRIPTS / "assemble-rootfs.sh", root, "btrfs", uuid, image],
                   env={**os.environ, "UMI_NATIVE_BTRFS": "1"}, check=True)
    size = image.stat().st_size
    if not (128 << 20) <= size <= SYSTEM_BYTES or size % SECTOR_BYTES:
        raise ValueError("Btrfs image does not fit the reference userdata partition")
    installed = json.loads((root / "etc/umi-build/uboot-trial-image.json").read_text(encoding="utf-8"))
    return image, {
        "format": 1, "source": source, "release": installed["release"],
        "project": project, "firmware_sha256": args.firmware_sha256,
        "root_uuid": uuid, "slot_digest": installed["slot_digest"],
        "official_audit_sha256": sha(official / "audit.json"),
        "image": {"bytes": size, "sha256": sha(image)},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path)
    parser.add_argument("official", type=Path, help="prebuilt c1193 output, or BSP Linux source with --build-bsp")
    parser.add_argument("trial", type=Path, help="prebuilt trial bundle, or reference EFI slot with --build-bsp")
    parser.add_argument("firmware", type=Path)
    parser.add_argument("firmware_sha256")
    parser.add_argument("output", type=Path)
    parser.add_argument("--build-bsp", action="store_true", help="build c1193 and the trial bundle in one run")
    for name in ("raid-glibc", "bluez-deb", "regdb-deb"):
        parser.add_argument(f"--{name}", type=Path)
    args = parser.parse_args()
    try:
        if os.geteuid() != 0:
            raise ValueError("Use root on Linux to preserve numeric owners, ACLs and xattrs")
        args.output.mkdir(mode=0o700)
        try:
            with tempfile.TemporaryDirectory(dir=args.output, prefix=".build-") as directory:
                image, manifest = assemble(args, Path(directory))
                image.rename(args.output / "rootfs.img")
                (args.output / "install.json").write_text(
                    json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        except BaseException:
            for name in ("rootfs.img", "install.json"):
                (args.output / name).unlink(missing_ok=True)
            args.output.rmdir()
            raise
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Recovery media build failed: {error}\n")


if __name__ == "__main__":
    main()
