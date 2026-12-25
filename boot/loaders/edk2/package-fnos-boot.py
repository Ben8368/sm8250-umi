#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Package a host-only Umi EDK2/fnOS Boot candidate without a physical ESP."""
import argparse
from hashlib import sha1, sha256
import json
from pathlib import Path
import runpy
import struct
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
PACK = runpy.run_path(str(HERE / "package-linux-efi.py"))
WRAPPER = runpy.run_path(str(HERE / "package-ram-experiment.py"))
SECTIONS = runpy.run_path(str(HERE / "package-dtb-control.py"))["sections"]
NATIVE = PACK["NATIVE"]
RECORDED = PACK["GENERIC"]["recorded_file"]
DTBO_CHECK = HERE.parents[2] / "devices/xiaomi/umi/boot/abl/tools/check-installed-dtbo.py"
TEMPLATE = "Mu-umiLinux-v2-4096-abl-addresses.img"
BASE_LAYOUT = WRAPPER["ABL_CONTROL"]
BOOT_LAYOUT = WRAPPER["Layout"]("embedded-fnos", 2, 4096, 0, 0x6100000)


def digest(data):
    return sha256(data).hexdigest()


def preflight_dtbo(table, boot_dtb):
    """Check every overlay against the exact outer DTB used in the candidate."""
    with tempfile.TemporaryDirectory(prefix="umi-fnos-dtbo-") as tmp:
        table_path, base_path = Path(tmp) / "dtbo.img", Path(tmp) / "boot.dtb"
        table_path.write_bytes(table)
        base_path.write_bytes(boot_dtb)
        result = subprocess.run([sys.executable, "-B", str(DTBO_CHECK), str(table_path),
                                 "all", str(base_path), "--protect-live"],
                                capture_output=True, text=True)
        if result.returncode:
            raise ValueError(f"DTBO preflight failed: {result.stderr.strip()}")
    return {"dtbo_sha256": digest(table), "dtbo_index": "all", "dtbo_protect_live": True,
            "dtbo_checker_sha256": digest(DTBO_CHECK.read_bytes())}


def wrap(template, fat, shim, fd, template_dtb, boot_dtb):
    """Wrap the firmware with the native boot DTB and audit all sections."""
    if len(fat) != PACK["FAT_BYTES"]:
        raise ValueError("unexpected RAM FAT size")
    WRAPPER["check_shim_fd"](shim, fd)
    WRAPPER["verify_image"](template, BASE_LAYOUT, shim + fd, template_dtb, SECTIONS(template)[1])
    if len(boot_dtb) < 40 or boot_dtb[:4] != b"\xd0\x0d\xfe\xed":
        raise ValueError("expected the native boot FDT")
    if not 40 <= struct.unpack_from(">I", boot_dtb, 4)[0] <= len(boot_dtb):
        raise ValueError("invalid native boot FDT size")
    kernel, _, _ = SECTIONS(template)
    header = bytearray(template[:4096])
    struct.pack_into("<I", header, 16, len(fat))
    struct.pack_into("<I", header, 1648, len(boot_dtb))
    struct.pack_into("<Q", header, 1652, BOOT_LAYOUT.dtb_offset)
    identity = sha1()
    for section in (kernel, fat, b"", b"", boot_dtb):
        identity.update(section)
        identity.update(struct.pack("<I", len(section)))
    header[576:608] = identity.digest().ljust(32, b"\0")
    image = bytes(header) + b"".join(part + bytes(-len(part) % 4096) for part in (kernel, fat, boot_dtb))
    WRAPPER["verify_image"](image, BOOT_LAYOUT, shim + fd, boot_dtb, fat)
    return image


def inputs(build, native_boot, native_sha, root_uuid):
    manifest = json.loads(RECORDED(build, "overlay-manifest.json"))
    lock = json.loads((HERE / "source-lock.json").read_text(encoding="utf-8"))
    expected = {
        "schema": 2, "profile": "umiLinux", "source_commit": lock["commit"],
        "submodules": lock["submodules"], "nested_submodules": lock.get("nested_submodules", {}),
        "runtime_reset": True, "runtime_warm": False, "runtime_shutdown": False,
        "fnos_boot_sha256": native_sha, "fnos_root_uuid": root_uuid, "fnos_esp_uuid": None,
        "umi_ufs_handoff_identity": False, "umi_ufs_reserved_context_bank": None,
        "umi_smmu_survey": False,
    }
    if any(key not in manifest or manifest[key] != value for key, value in expected.items()):
        raise ValueError("expected matching pinned native firmware without an ESP, UFS adapter or survey")
    # Both payload and DTB must come from the same digest-validated snapshot.
    native = native_boot.read_bytes()
    files = PACK["payloads"](None, build, False, runtime_reset=True,
                             native_inputs=(native, native_sha, root_uuid), umi_wrapper=True)
    shim, fd, dtb, template = (RECORDED(build, name) for name in
                               ("BootShim.bin", "SILICIUM_UEFI.fd", "umiLinux.dtb", TEMPLATE))
    if (digest(dtb) != lock["device_dtb_sha256"] or
            manifest.get("device_dtb_sha256") != lock["device_dtb_sha256"]):
        raise ValueError("expected the pinned Umi CSOT device tree")
    image, initrd, _ = NATIVE["payload"](native, native_sha, root_uuid)
    boot_dtb = SECTIONS(native)[2]
    metadata = {
        "schema": 1, "mode": "abl-edk2-ram-fat", "native_boot_sha256": native_sha,
        "root_uuid": root_uuid, "kernel_sha256": digest(image), "initrd_sha256": digest(initrd),
        "firmware_sha256": digest(fd), "shim_sha256": digest(shim), "dtb_sha256": digest(dtb),
        "boot_dtb_sha256": digest(boot_dtb),
        "firmware_manifest_sha256": digest(RECORDED(build, "overlay-manifest.json")),
        "template_sha256": digest(template), "payload_id": PACK["GENERIC"]["payload_id"](image, initrd),
    }
    return files, (template, shim, fd, dtb, boot_dtb), metadata


def check_capacity(image, capacity_mib):
    if capacity_mib <= 0 or len(image) > capacity_mib * 1024**2:
        raise ValueError("candidate exceeds the specified Boot partition capacity")


def records(image, metadata, capacity_mib):
    check_capacity(image, capacity_mib)
    manifest = {**metadata, "boot_capacity_mib": capacity_mib,
                "boot_bytes": len(image), "boot_sha256": digest(image)}
    encoded = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    sums = f"{digest(image)}  boot.img\n{digest(encoded)}  manifest.json\n".encode()
    return {"boot.img": image, "manifest.json": encoded, "SHA256SUMS": sums}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path, help="matching EDK2 build evidence directory")
    parser.add_argument("output", type=Path, help="new candidate directory")
    parser.add_argument("--fnos-boot", type=Path, required=True)
    parser.add_argument("--fnos-boot-sha256", required=True)
    parser.add_argument("--fnos-root-uuid", required=True)
    parser.add_argument("--dtbo", type=Path, required=True, help="installed or intended Android DTBO image")
    parser.add_argument("--boot-capacity-mib", type=int, required=True, help="planned Boot partition capacity")
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    try:
        files, parts, metadata = inputs(args.build, args.fnos_boot, args.fnos_boot_sha256, args.fnos_root_uuid)
        template, shim, fd, dtb, boot_dtb = parts
        metadata.update(preflight_dtbo(args.dtbo.read_bytes(), boot_dtb))
        with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
            work = Path(tmp)
            fat_path = work / "boot.fat"
            if args.verify_only:
                image = (args.output / "boot.img").read_bytes()
                _, fat, _ = SECTIONS(image)
                fat_path.write_bytes(fat)
            else:
                if args.output.exists() or args.output.is_symlink():
                    raise ValueError("output directory already exists")
                fat = PACK["make_fat"](fat_path, files)
                image = wrap(template, fat, shim, fd, dtb, boot_dtb)
            PACK["verify_fat"](fat_path, files)
            if wrap(template, fat, shim, fd, dtb, boot_dtb) != image:
                raise ValueError("Boot image differs from the verified firmware and FAT")
            expected = records(image, metadata, args.boot_capacity_mib)
            if args.verify_only:
                for name, data in expected.items():
                    if (args.output / name).read_bytes() != data:
                        raise ValueError(f"candidate record differs: {name}")
            else:
                candidate = work / "candidate"
                candidate.mkdir()
                for name, data in expected.items():
                    (candidate / name).write_bytes(data)
                candidate.rename(args.output)
        print(f"Verified host-only Boot candidate: {digest(image)} ({len(image)} bytes)")
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
