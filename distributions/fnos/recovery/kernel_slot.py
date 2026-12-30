#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Collect a matching 7.3 CSOT kernel, initramfs and DTB into a Recovery slot."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

from build import kernel_release


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def collect(kernel, initrd, output, busybox_sha256=None):
    release = (kernel / "include/config/kernel.release").read_text().strip()
    selection = (kernel / "kernel-source.tsv").read_text().strip().split("\t")
    if (len(selection) != 2 or not re.fullmatch(r"7\.3\.[0-9]+", selection[0])
            or not re.fullmatch(r"[0-9a-f]{40}", selection[1])
            or release not in (selection[0] + "-csot-recovery", selection[0] + "-csot-sm8250")):
        raise ValueError("Kernel release and Linux source identity disagree")
    if busybox_sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", busybox_sha256):
        raise ValueError("Invalid BusyBox digest")
    image = kernel / "arch/arm64/boot/Image"
    if kernel_release(image.read_bytes()) != release:
        raise ValueError("Image release does not match kernel configuration")
    paths = {"Image": image, "initramfs": initrd, "umi.dtb": kernel / "boot-csot.dtb"}
    for path in paths.values():
        if path.is_symlink() or not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Invalid kernel input: {path}")
    output.mkdir()
    for name, path in paths.items():
        shutil.copyfile(path, output / name)
    manifest = {"format": 1, "kernel_release": release, "linux_commit": selection[1],
                "config_sha256": sha(kernel / ".config"),
                "staged_source_sha256": sha(kernel / "staged-source.sha256"),
                "files": {name: {"size": (output / name).stat().st_size,
                                 "sha256": sha(output / name)} for name in paths}}
    if busybox_sha256 is not None:
        manifest["busybox_sha256"] = busybox_sha256
    (output / "boot.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kernel", type=Path, help="output directory from the Umi kernel build")
    parser.add_argument("initrd", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--busybox-sha256")
    args = parser.parse_args()
    try:
        print(json.dumps(collect(args.kernel, args.initrd, args.output, args.busybox_sha256), indent=2))
    except (OSError, ValueError) as error:
        parser.exit(1, f"Recovery slot creation failed: {error}\n")


if __name__ == "__main__":
    main()
