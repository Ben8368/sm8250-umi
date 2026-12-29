# SPDX-License-Identifier: GPL-2.0-only
"""Pack and verify pinned Umi kernel archives without contacting a release service."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import tarfile
import tempfile


SHA = r"[0-9a-f]{40}"
HASH = r"[0-9a-f]{64}"
PROFILE_RATE = {"csot": "90"}
LOCAL_MODEM_PROFILE = "csot-touch-audio-lte"
LOCAL_TOUCH_PROFILES = {"csot-touch", "csot-touch-audio", LOCAL_MODEM_PROFILE}
LOCAL_AUDIO_PROFILES = {"csot-audio", "csot-touch-audio", LOCAL_MODEM_PROFILE}
LOCAL_PROFILE_RATE = {**PROFILE_RATE, **dict.fromkeys(LOCAL_TOUCH_PROFILES | LOCAL_AUDIO_PROFILES, "90")}
VERSION = r"(?:6\.18|7\.3)\.(?:0|[1-9][0-9]*)"
ASSET = re.compile(rf"(?P<version>{VERSION})-qualcomm-sm8250-xiaomi-umi-csot\.tar\.gz")
BOOT_FILES = ("arch/arm64/boot/Image", "boot-csot.dtb", "native-display-cmdline")
FILES = (*BOOT_FILES, "include/config/kernel.release", ".config", "System.map",
         "SHA256SUMS", "refresh", "kernel-source.tsv", "armbian-patches.tsv", "display-source.sha", "build.json")


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_kernel(root):
    for name in FILES[:-1]:
        if not (root / name).is_file():
            raise ValueError(f"Missing kernel file: {name}")
    version, commit = (root / "kernel-source.tsv").read_text().split()
    rate = (root / "refresh").read_text().strip()
    release = f"{version}-csot-sm8250"
    if (not re.fullmatch(VERSION, version) or not re.fullmatch(r"[0-9a-f]{40}", commit)
            or rate != "90"
            or (root / "include/config/kernel.release").read_text().strip() != release):
        raise ValueError("Umi kernel source, refresh rate and kernel.release do not agree")
    expected = {name: sha256(root / name) for name in BOOT_FILES}
    actual = {}
    for line in (root / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        if name in actual:
            raise ValueError(f"Duplicate boot checksum for {name}")
        actual[name] = digest
    if actual != expected:
        raise ValueError("Umi boot files failed SHA256SUMS verification")
    return version, rate, release


def pack(kernel, module_root, output, profile, source):
    version, rate, release = read_kernel(kernel)
    module_path = f"lib/modules/{release}"
    if not (module_root / module_path / "modules.dep").is_file():
        raise ValueError(f"Missing installed module index for {release}")
    name = f"{version}-qualcomm-sm8250-xiaomi-umi-csot.tar.gz"
    with tempfile.TemporaryDirectory(dir=output) as work:
        bundle = Path(work) / name
        identity = Path(work) / "build.json"
        identity.write_text(json.dumps({
            "version": version, "profile": profile, "source_commit": source,
            "linux_commit": (kernel / "kernel-source.tsv").read_text().split()[1],
            "patches_sha256": sha256(kernel / "armbian-patches.tsv"),
        }, sort_keys=True) + "\n")
        profile_marker = kernel / "touch-profile"
        touch = profile_marker.read_text().strip() if profile_marker.is_file() else "off"
        expected_touch = "st-fts" if profile in LOCAL_TOUCH_PROFILES else "off"
        audio_marker = kernel / "audio-profile"
        audio = audio_marker.read_text().strip() if audio_marker.is_file() else "0"
        expected_audio = "1" if profile in LOCAL_AUDIO_PROFILES else "0"
        modem_marker = kernel / "modem-profile"
        modem = modem_marker.read_text().strip() if modem_marker.is_file() else "0"
        expected_modem = "1" if profile == LOCAL_MODEM_PROFILE else "0"
        if (LOCAL_PROFILE_RATE.get(profile) != rate or touch != expected_touch
                or audio != expected_audio or modem != expected_modem or not re.fullmatch(SHA, source)):
            raise ValueError("Build profile or source SHA does not match the package")
        with tarfile.open(bundle, "w:gz", compresslevel=3) as archive:
            for name_in_bundle in FILES[:-1]:
                archive.add(kernel / name_in_bundle, arcname=name_in_bundle)
            archive.add(identity, arcname="build.json")
            archive.add(module_root / module_path, arcname=module_path)
        # Never overwrite an existing package for this version and profile.
        os.link(bundle, output / name)
    print(output / name)


def unpack_kernel(bundle, version, rate, provenance, output):
    module_path = f"lib/modules/{version}-csot-sm8250"
    with tarfile.open(bundle, "r:gz") as archive:
        members = archive.getmembers()
        seen = set()
        for member in members:
            name = member.name
            allowed = (name in FILES and member.isfile()) or (
                (name == module_path or name.startswith(module_path + "/"))
                and (member.isdir() or member.isfile())
            )
            if not allowed or name in seen or ".." in Path(name).parts:
                raise ValueError(f"Unexpected kernel archive member: {name}")
            seen.add(name)
        extract_kernel_members(archive, members, output)
    build = read_build(output)
    if (not (output / module_path / "modules.dep").is_file()
            or any(build[key] != provenance[key] for key in build)):
        raise ValueError(f"Archive contents or provenance do not match {bundle.name}")


def extract_kernel_members(archive, members, output):
    """Extract validated regular files and directories on Python 3.11+ safely."""
    output.mkdir(parents=True, exist_ok=True)
    root = output.resolve()
    for member in members:
        name = PurePosixPath(member.name)
        target = output.joinpath(*name.parts)
        resolved = target.resolve()
        if name.is_absolute() or ".." in name.parts or not resolved.is_relative_to(root):
            raise ValueError(f"Unsafe kernel archive member: {member.name}")
        if member.isdir():
            target.mkdir(parents=True, exist_ok=True)
            target.chmod(0o755)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        source = archive.extractfile(member)
        if source is None:
            raise ValueError(f"Unreadable kernel archive member: {member.name}")
        with source, target.open("xb") as destination:
            shutil.copyfileobj(source, destination)
        target.chmod(0o644)


def read_build(root):
    version, rate, _ = read_kernel(root)
    build = json.loads((root / "build.json").read_text())
    if (set(build) != {"source_commit", "linux_commit", "profile", "version", "patches_sha256"}
            or LOCAL_PROFILE_RATE.get(build["profile"]) != rate or build["version"] != version
            or not re.fullmatch(SHA, build["source_commit"])
            or build["linux_commit"] != (root / "kernel-source.tsv").read_text().split()[1]
            or build["patches_sha256"] != sha256(root / "armbian-patches.tsv")):
        raise ValueError("Build identity differs from the kernel bundle")
    return build


def open_local_package(args, root, unpacked):
    """Copy the selected byte stream once, verify it, and extract only known files."""
    path = args.local_package
    match = ASSET.fullmatch(path.name)
    if (path.is_symlink() or not path.is_file() or not match
            or args.profile not in LOCAL_PROFILE_RATE
            or not all(re.fullmatch(pattern, value or "") for pattern, value in
                       ((SHA, args.source), (SHA, args.linux_commit), (HASH, args.package_sha256)))):
        raise ValueError("Require a regular local Umi package, pinned source/Linux SHAs, profile and SHA-256")
    bundle = root / path.name
    shutil.copyfile(path, bundle)
    if sha256(bundle) != args.package_sha256:
        raise ValueError("Local package SHA-256 mismatch")
    # Match the identity again after safe extraction and verify the patch manifest
    # and boot checksums, not just the claimed archive filename.
    with tarfile.open(bundle, "r:gz") as archive:
        member = archive.getmember("armbian-patches.tsv")
        if not member.isfile() or member.size > 16 * 1024 * 1024:
            raise ValueError("Invalid patch manifest in local package")
        patches_sha = hashlib.sha256(archive.extractfile(member).read()).hexdigest()
    data = {"source_commit": args.source, "linux_commit": args.linux_commit,
            "profile": args.profile, "version": match["version"], "patches_sha256": patches_sha,
            "package_sha256": args.package_sha256, "schema": 2, "build_origin": "local",
            "build_repository": args.source_repo, "branch": args.source_branch}
    unpack_kernel(bundle, match["version"], LOCAL_PROFILE_RATE[args.profile], data, unpacked)
    return bundle, data


def fetch_local(args):
    output = args.output
    if output.exists() or output.is_symlink():
        raise ValueError(f"Output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        root = Path(work)
        unpacked = root / "kernel-files"
        _, data = open_local_package(args, root, unpacked)
        (unpacked / "local-build.json").write_text(json.dumps({**data, "status": "local-debug"}, indent=2) + "\n")
        unpacked.rename(output)
