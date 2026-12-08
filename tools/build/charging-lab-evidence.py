#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verify the offline handoff from a CSOT lab kernel build to the RAM packer."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess


PROFILES = ("off", "observe", "link", "epp", "buck")
RX_FLAGS = ("CHARGER_UMI_RX1619", "UMI_RX_LINK", "UMI_RX_EPP", "UMI_RX_BUCK")
PAYLOAD = {"arch/arm64/boot/Image", "boot-csot.dtb", "native-display-cmdline"}
KERNEL_COPY = PAYLOAD | {".config", "include/config/kernel.release"}
TOP_EVIDENCE = {"project.sha", "project-status.txt", "profile", "kernel-source.tsv",
                "armbian-patches.tsv", "wireless-rx-profile", "kernel-toolchain.txt",
                "kernel/.config", "kernel/include/config/kernel.release", "kernel/SHA256SUMS"}


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, *args], text=True)


def project_status(repo, work):
    tracked = git(repo, "status", "--porcelain=v1", "--untracked-files=no")
    args = ["ls-files", "--others", "--exclude-standard", "--", "."]
    if work.is_relative_to(repo) and work != repo:
        args.append(f":(exclude,literal){work.relative_to(repo).as_posix()}")
    return tracked + "".join(f"?? {name}\n" for name in git(repo, *args).splitlines())


def source_sha(repo, work):
    evidence = work / "evidence"
    commit = (evidence / "project.sha").read_text().strip()
    if not re.fullmatch(r"[0-9a-f]{40}", commit) or commit != git(repo, "rev-parse", "HEAD").strip():
        raise ValueError("project SHA does not match the kernel build")
    if (evidence / "project-status.txt").read_text().strip() or project_status(repo, work):
        raise ValueError("charging RAM images require a clean source checkout at build and pack time")
    return commit


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_manifest(root, manifest, required, *, exact=False):
    entries = {}
    for line in manifest.read_text().splitlines():
        match = re.fullmatch(r"([a-f0-9]{64}) [ *](?:\./)?([A-Za-z0-9_.,+/@-]+)", line)
        if not match:
            raise ValueError(f"invalid checksum entry in {manifest.name}: {line!r}")
        expected, name = match.groups()
        path = root / name
        if (name in entries or name.startswith('/') or '..' in Path(name).parts
                or Path(name).as_posix() != name or path.resolve() != path):
            raise ValueError(f"invalid or duplicate checksum path: {name}")
        entries[name] = expected
    missing = required - entries.keys()
    extra = entries.keys() - required if exact else set()
    if missing or extra:
        raise ValueError(f"incomplete or unexpected entries in {manifest.name}: "
                         f"missing={sorted(missing)}, extra={sorted(extra)}")
    for name, expected in entries.items():
        if digest(root / name) != expected:
            raise ValueError(f"checksum mismatch for {name} ({manifest.parent.name})")
    return entries.keys()


def verify_config(config, rx):
    enabled = set(RX_FLAGS[:PROFILES.index(rx)])
    if rx == "observe":
        enabled.add("UMI_RX_DIAGNOSTIC")
    values = {key: [] for key in (*RX_FLAGS, "UMI_RX_DIAGNOSTIC")}
    for line in config.read_text().splitlines():
        match = re.fullmatch(r"CONFIG_(\w+)=(.*)|# CONFIG_(\w+) is not set", line)
        if match:
            key, value, disabled = match.groups()
            if (key or disabled) in values:
                values[key or disabled].append(value if key else "n")
    for key, actual in values.items():
        # olddefconfig omits invisible symbols instead of writing an unset line.
        allowed = (["y"],) if key in enabled else ([], ["n"])
        if actual not in allowed:
            raise ValueError(f"RX profile {rx} disagrees with effective .config: CONFIG_{key}")


def require_same(left, right):
    if digest(left) != digest(right):
        raise ValueError(f"kernel build and evidence disagree: {left.name}")


def verify(repo, work):
    evidence = work / "evidence"
    kernel = work / "kernel"
    kout = kernel / "csot-out"
    # Verify the build's metadata before using any of it to choose a profile or name an image.
    entries = verify_manifest(evidence, evidence / "SHA256SUMS", TOP_EVIDENCE)
    build_log = evidence / "build.log"
    if not build_log.is_file() or build_log.stat().st_size == 0:
        raise ValueError("missing or empty lab kernel build log")
    commit = source_sha(repo, work)
    profile = (evidence / "profile").read_text().strip()
    if profile not in ("lab-60", "lab-90"):
        raise ValueError("a lab kernel build is required")
    require_same(kout / "wireless-rx-profile", evidence / "wireless-rx-profile")
    rx = (evidence / "wireless-rx-profile").read_text().strip()
    if rx not in PROFILES:
        raise ValueError(f"unknown RX profile: {rx}")
    verify_config(evidence / "kernel/.config", rx)
    for name in ("kernel-source.tsv", "armbian-patches.tsv"):
        require_same(kout / name, evidence / name)
    version, linux_sha = (evidence / "kernel-source.tsv").read_text().split()
    if (not re.fullmatch(r"6\.18\.\d+", version) or not re.fullmatch(r"[0-9a-f]{40}", linux_sha)
            or (kout / "refresh").read_text().strip() != profile.removeprefix("lab-")
            or (evidence / "kernel/include/config/kernel.release").read_text().strip() != f"{version}-csot-lab"):
        raise ValueError("lab refresh, Linux source or kernel release does not match build evidence")
    for name in KERNEL_COPY | {"SHA256SUMS"}:
        require_same(kout / name, evidence / "kernel" / name)
    verify_manifest(evidence / "kernel", evidence / "kernel/SHA256SUMS", PAYLOAD, exact=True)
    name = "wireless-rx-source.sha256"
    if rx != "off":
        if name not in entries:
            raise ValueError("missing wireless source checksums in the build evidence")
        require_same(kout / name, evidence / name)
        staged = "linux/drivers/power/supply/umi-wired/"
        power = kernel / "board-lab-inputs/kernel/power"
        inputs = {p.relative_to(kernel).as_posix() for p in power.rglob("*") if p.is_file()}
        if not inputs:
            raise ValueError("missing wireless source snapshot")
        inputs.update(staged + file for file in ("rx1619.c", "rx1619-mailbox.h"))
        verify_manifest(kernel, evidence / name, inputs, exact=True)
    elif name in entries or (evidence / name).exists() or (kout / name).exists():
        raise ValueError("unexpected wireless source checksums for off")
    if (evidence / "actions.tsv").exists() and "actions.tsv" not in entries:
        raise ValueError("unsealed CI provenance: actions.tsv")
    return profile, rx, commit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "check-source", "verify"))
    parser.add_argument("repo", type=Path)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    repo, work = args.repo.resolve(), args.work.resolve()
    try:
        if args.action == "status":
            print(project_status(repo, work), end="")
        elif args.action == "check-source":
            source_sha(repo, work)
        else:
            print(*verify(repo, work))
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Charging lab evidence rejected: {exc}\n")


if __name__ == "__main__":
    main()
