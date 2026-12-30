#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build a Recovery bundle from a verified Umi EFI slot."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import struct

HERE = Path(__file__).resolve().parent
ALIGN = 4096
FILES = ("Image", "initramfs", "umi.dtb")
LIMITS = (128 << 20, 128 << 20, 2 << 20)


def kernel_release(image):
    """Require the previously supported 7.3 CSOT kernel family."""
    match = re.search(rb"Linux version (7\.3\.[0-9]+-csot-(?:recovery|sm8250)) ", image)
    if not match:
        raise ValueError("Expected a Linux 7.3.y CSOT Umi kernel")
    return match.group(1).decode("ascii")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pad(data):
    return data + b"\0" * (-len(data) % 4)


def entry(name, ino, mode, data):
    name = name.encode("ascii") + b"\0"
    fields = (ino, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name), 0)
    return pad(b"070701" + b"".join(f"{v:08x}".encode() for v in fields) + name) + pad(data)


def static_arm64(path, label):
    if path.is_symlink() or not path.is_file() or not 64 <= path.stat().st_size <= 4 << 20:
        raise ValueError(f"Expected a bounded regular {label} file")
    image = path.read_bytes()
    if (not 64 <= len(image) <= 4 << 20 or image[:6] != b"\x7fELF\x02\x01"
            or struct.unpack_from("<H", image, 18)[0] != 183):
        raise ValueError(f"Expected a static ARM64 {label}")
    offset = struct.unpack_from("<Q", image, 32)[0]
    entry_size, count = struct.unpack_from("<HH", image, 54)
    if entry_size != 56 or not count or offset < 64 or offset + count * entry_size > len(image):
        raise ValueError(f"Expected a static ARM64 {label}")
    types = {struct.unpack_from("<I", image, offset + i * entry_size)[0] for i in range(count)}
    if 1 not in types or 3 in types:
        raise ValueError(f"Expected a static ARM64 {label}")
    return image


def installer_elf(path):
    return static_arm64(path, "Recovery installer")


def minimal_initrd(busybox, sha256):
    """Build early userspace with only the applets used by Recovery init."""
    binary = static_arm64(busybox, "BusyBox")
    if digest(binary) != sha256:
        raise ValueError("BusyBox digest mismatch")
    archive = entry("bin", 1, 0o040755, b"")
    archive += entry("bin/busybox", 2, 0o100755, binary)
    for ino, name in enumerate(("cat", "ln", "mkdir", "mount", "readlink",
                                "reboot", "sh", "sleep", "uname"), 3):
        archive += entry(f"bin/{name}", ino, 0o120777, b"busybox")
    archive += entry("TRAILER!!!", 0, 0, b"")
    return gzip.compress(archive, mtime=0)


def recovery_initrd(base, installer=None, menu=None):
    if not base.startswith((b"\x28\xb5\x2f\xfd", b"\x1f\x8b", b"070701")):
        raise ValueError("Expected zstd, gzip or newc base initramfs")
    overlay = entry("init", 1, 0o100755, (HERE / "init").read_bytes())
    if installer is not None:
        overlay += entry("umi-install", 2, 0o100755, installer)
    if menu is not None:
        notice = (HERE.parents[2] / "devices/xiaomi/umi/menu/DejaVu-LICENSE.txt").read_bytes()
        overlay += entry("umi-menu", 3, 0o100755, menu)
        overlay += entry("DejaVu-LICENSE.txt", 4, 0o100644, notice)
    overlay += entry("TRAILER!!!", 0, 0, b"")
    return base + b"\0" * (-len(base) % 4) + overlay


def checked_slot(slot):
    manifest = json.loads((slot / "boot.json").read_text(encoding="utf-8"))
    files = {}
    for name, limit in zip(FILES, LIMITS):
        info = manifest["files"][name]
        if (type(info["size"]) is not int or not 0 < info["size"] <= limit
                or not re.fullmatch(r"[0-9a-f]{64}", info["sha256"])):
            raise ValueError(f"Invalid slot metadata: {name}")
        path = slot / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size != info["size"]:
            raise ValueError(f"Invalid slot file: {name}")
        data = path.read_bytes()
        if digest(data) != info["sha256"]:
            raise ValueError(f"Slot digest mismatch: {name}")
        files[name] = data
    image, dtb = files["Image"], files["umi.dtb"]
    if len(image) < 64 or image[:2] != b"MZ" or image[56:60] != b"ARMd":
        raise ValueError("Expected ARM64 EFI Image")
    kernel_release(image)
    if (len(dtb) < 40 or dtb[:4] != b"\xd0\x0d\xfe\xed"
            or not 40 <= struct.unpack_from(">I", dtb, 4)[0] <= len(dtb)):
        raise ValueError("Invalid DTB")
    return files


def pack(files):
    bundle = bytearray()
    records = {}
    for name, limit in zip(FILES, LIMITS):
        data = files[name]
        if not 0 < len(data) <= limit:
            raise ValueError(f"Invalid recovery size: {name}")
        records[name] = {"offset": len(bundle), "size": len(data), "sha256": digest(data)}
        bundle.extend(data)
        bundle.extend(b"\0" * (-len(bundle) % ALIGN))
    if len(bundle) > 128 << 20:
        raise ValueError("Recovery bundle exceeds the reference partition capacity")
    return bytes(bundle), records


def build(slot, output, installer_path=None, menu_path=None):
    files = checked_slot(slot)
    slot_manifest = json.loads((slot / "boot.json").read_text(encoding="utf-8"))
    installer = installer_elf(installer_path) if installer_path is not None else None
    menu = static_arm64(menu_path, "Recovery menu") if menu_path is not None else None
    files["initramfs"] = recovery_initrd(files["initramfs"], installer, menu)
    bundle, records = pack(files)
    output.mkdir()
    (output / "recovery.bin").write_bytes(bundle)
    manifest = {
        "format": 1, "bundle_sha256": digest(bundle), "files": records,
        "kernel_release": kernel_release(files["Image"]),
        "base_slot_manifest_sha256": digest((slot / "boot.json").read_bytes()),
        "init_sha256": digest((HERE / "init").read_bytes()),
    }
    if "busybox_sha256" in slot_manifest:
        manifest["busybox_sha256"] = slot_manifest["busybox_sha256"]
    if "linux_commit" in slot_manifest:
        manifest["kernel_source"] = {key: slot_manifest[key] for key in
                                     ("linux_commit", "config_sha256", "staged_source_sha256")}
    if installer is not None:
        manifest["installer_sha256"] = digest(installer)
    if menu is not None:
        manifest["menu_sha256"] = digest(menu)
    (output / "recovery.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def header(directory):
    manifest = json.loads((directory / "recovery.json").read_text(encoding="utf-8"))
    bundle = (directory / "recovery.bin").read_bytes()
    if manifest["format"] != 1 or digest(bundle) != manifest["bundle_sha256"]:
        raise ValueError("Recovery bundle digest mismatch")
    files = {}
    for name in FILES:
        record = manifest["files"][name]
        offset, size = record["offset"], record["size"]
        if type(offset) is not int or type(size) is not int or offset < 0 or size <= 0:
            raise ValueError("Invalid recovery record")
        files[name] = bundle[offset:offset + size]
    rebuilt, records = pack(files)
    if rebuilt != bundle or records != manifest["files"]:
        raise ValueError("Recovery bundle layout mismatch")
    lines = ["/* Generated by Recovery build.py; do not edit. */"]
    for name in FILES:
        record = records[name]
        sha = ", ".join("0x" + record["sha256"][i:i+2] for i in range(0, 64, 2))
        lines.append(f'{{ {record["offset"]}, {record["size"]}, {{ {sha} }} }},')
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("build")
    create.add_argument("slot", type=Path, help="verified Umi EFI slot directory")
    create.add_argument("output", type=Path, help="new bundle directory")
    create.add_argument("--installer", type=Path, help="static ARM64 executable from build-installer.sh")
    create.add_argument("--menu", type=Path, help="static ARM64 executable from build-menu.sh")
    inspect = sub.add_parser("header")
    inspect.add_argument("directory", type=Path, help="bundle directory")
    ramdisk = sub.add_parser("initramfs")
    ramdisk.add_argument("busybox", type=Path, help="static ARM64 BusyBox executable")
    ramdisk.add_argument("sha256", help="verified SHA-256 of BusyBox")
    ramdisk.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "build":
            print(json.dumps(build(args.slot, args.output, args.installer, args.menu), indent=2))
        elif args.command == "header":
            print(header(args.directory), end="")
        else:
            initrd = minimal_initrd(args.busybox, args.sha256)
            with args.output.open("xb") as stream:
                stream.write(initrd)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Recovery bundle failed: {error}\n")


if __name__ == "__main__":
    main()
