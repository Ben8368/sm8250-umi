#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Validate tracked project metadata; immutable vendor snapshots are checked on import."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tomllib

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import docs_governance  # noqa: E402
import source_size  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source"))
from archive_lock import LOCKS, read_lock  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
FILES = subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "-z"]).decode().split("\0")[:-1]
PROJECT = (".github/", "boot/", "devices/", "distributions/", "docs/", "platforms/", "tools/")
VENDOR = "platforms/qualcomm/sm8250/sources/"
# Run the redacting content gate before YAML/JSON parsers can echo source text.
errors = docs_governance.run(ROOT)
if errors:
    raise SystemExit("\n".join(errors))


def expect(value, context):
    if not value:
        errors.append(context)


for name in FILES:
    if name.startswith(VENDOR) or (not name.startswith(PROJECT) and "/" in name):
        continue
    path = ROOT / name
    if not path.is_file():
        continue
    try:
        if path.suffix in {".yaml", ".yml"}:
            list(yaml.safe_load_all(path.read_text(encoding="utf-8")))
        elif path.suffix == ".json":
            json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, yaml.YAMLError) as error:
        errors.append(f"{name}: {error}")


def file(path):
    return ROOT / path


def digest(path):
    return hashlib.sha256(file(path).read_bytes()).hexdigest()


sha = r"[0-9a-f]{40}"
hash256 = r"[0-9a-f]{64}"
abl_lock = json.loads(file("devices/xiaomi/umi/boot/abl/baseline/source-lock.json").read_text(encoding="utf-8"))
expect(bool(re.fullmatch(hash256, abl_lock["device_dtb_sha256"])), "invalid ABL baseline DTB digest")
uboot_lock = json.loads(file("boot/loaders/u-boot/source-lock.json").read_text(encoding="utf-8"))
expect(bool(re.fullmatch(sha, uboot_lock["revision"])), "invalid U-Boot source pin")
expect(bool(re.fullmatch(hash256, uboot_lock["sha256"])), "invalid U-Boot archive digest")
linux_lock = file("platforms/qualcomm/sm8250/kernel/source.sh").read_text(encoding="utf-8")
expect(re.search(rf"^umi_linux_locked_commit={sha}$", linux_lock, re.M), "invalid historical Linux commit")
donor = file("devices/xiaomi/umi/boot/abl/baseline/donor.sh").read_text(encoding="utf-8")
expect(re.search(rf"^umi_boot_donor_sha256={hash256}$", donor, re.M), "invalid historical ABL donor digest")
for path in (ROOT / "distributions/fnos/sources").glob("*.lock"):
    try:
        source = tomllib.loads(path.read_text(encoding="utf-8"))["source"]
        if path.name == "fnos-arm64-uefi-iso.lock":
            expect(bool(re.fullmatch(hash256, source["sha256"])) and source["bytes"] > 0
                   and bool(re.fullmatch(hash256, source["trimfs_sha256"]))
                   and source["trimfs_bytes"] > 0,
                   "the active fnOS ISO and trimfs userland require exact byte counts and digests")
    except (ValueError, KeyError) as error:
        errors.append(f"{path.name}: {error}")

for component in LOCKS:
    try:
        read_lock(component, ROOT)
    except (OSError, ValueError) as error:
        errors.append(str(error))

for line in file("LICENSES/retained.sha256").read_text(encoding="utf-8").splitlines():
    expected, path = line.split("  ", 1)
    expect(file(path).is_file() and digest(path) == expected, f"license text changed or missing: {path}")
for path in ("tools/build/boot.sh", "tools/build/image.sh",
             "tools/source/fetch.sh", "tools/verify/image.sh", "tools/verify/check-repository.py",
             "tools/verify/docs_governance.py"):
    expect("SPDX-License-Identifier: GPL-2.0-only" in file(path).read_text(encoding="utf-8"),
           f"missing new-entry SPDX: {path}")
size_errors, size_warnings, _, _ = source_size.check(ROOT)
for warning in size_warnings:
    print(warning)
errors.extend(size_errors)
if errors:
    raise SystemExit("\n".join(errors))
print("OK: repository metadata, source pins, notices and governance")
