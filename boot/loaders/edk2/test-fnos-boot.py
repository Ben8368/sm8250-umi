#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Test the host-only embedded fnOS Boot candidate with synthetic inputs."""
import gzip
from hashlib import sha1, sha256
import json
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
PACKAGE = runpy.run_path(str(HERE / "package-fnos-boot.py"))
FIXTURES = runpy.run_path(str(HERE / "test-fnos-efi-payload.py"))
ROOT = FIXTURES["ROOT"]


def firmware():
    shim = bytearray(64)
    shim[56:60] = b"ARMd"
    fd = bytes(PACKAGE["WRAPPER"]["FD_SIZE"])
    struct.pack_into("<QQ", shim, 8, PACKAGE["WRAPPER"]["FD_BASE"], len(shim) + len(fd))
    return bytes(shim), fd


def template(shim, fd, dtb):
    kernel = gzip.compress(shim + fd, mtime=0)
    fat = b"test RAM disk"
    header = bytearray(4096)
    header[:8] = b"ANDROID!"
    struct.pack_into("<9I", header, 8, len(kernel), 0x8000, len(fat), 0x1000000, 0, 0, 0x100, 4096, 2)
    struct.pack_into("<IQIIQ", header, 1632, 0, 0, 1660, len(dtb), 0x1f00000)
    identity = sha1()
    for part in (kernel, fat, b"", b"", dtb):
        identity.update(part)
        identity.update(struct.pack("<I", len(part)))
    header[576:608] = identity.digest().ljust(32, b"\0")
    return bytes(header) + b"".join(p + bytes(-len(p) % 4096) for p in (kernel, fat, dtb))


def build_fixture(root, native_dtb=None):
    boot = root / "native.img"
    cmd = f"console=tty0 root=UUID={ROOT} rootfstype=btrfs rootflags=subvolid=5 rootwait"
    pack = FIXTURES["PACK"]
    header, kernel, initrd, _ = pack["split_boot"](FIXTURES["fixture"](cmd))
    if native_dtb is None:
        native_dtb = b"\xd0\x0d\xfe\xed" + struct.pack(">I", 40) + bytes(32)
    boot.write_bytes(pack["pack_boot"](header, kernel, initrd, native_dtb, cmd.encode()))
    native_sha = sha256(boot.read_bytes()).hexdigest()
    image, initrd, _ = PACKAGE["NATIVE"]["payload"](boot, native_sha, ROOT)
    shim, fd = firmware()
    dtb = (HERE.parents[2] / "devices/xiaomi/umi/boot/abl/baseline/armbian-baseline-umi-csot.dtb").read_bytes()
    build = root / "build"
    (build / "AARCH64").mkdir(parents=True)
    app = bytearray(256)
    app[:2] = b"MZ"
    struct.pack_into("<I", app, 60, 64)
    app[64:70] = b"PE\0\0\x64\xaa"
    struct.pack_into("<H", app, 64 + 24 + 68, 10)
    app.extend("UMI_EFI_RAM2 checking Umi RAM device".encode("utf-16le"))
    app.extend(PACKAGE["PACK"]["GENERIC"]["payload_id"](image, initrd).encode("utf-16le"))
    lock = json.loads((HERE / "source-lock.json").read_text(encoding="utf-8"))
    manifest = {
        "schema": 2, "profile": "umiLinux",
        "source_commit": lock["commit"], "submodules": lock["submodules"],
        "nested_submodules": lock.get("nested_submodules", {}),
        "runtime_reset": True, "runtime_warm": False, "runtime_shutdown": False,
        "fnos_boot_sha256": native_sha, "fnos_root_uuid": ROOT, "fnos_esp_uuid": None,
        "umi_ufs_handoff_identity": False, "umi_ufs_reserved_context_bank": None, "umi_smmu_survey": False,
        "device_dtb_sha256": sha256(dtb).hexdigest(),
    }
    files = {
        "overlay-manifest.json": json.dumps(manifest).encode(), "BootShim.bin": shim,
        "SILICIUM_UEFI.fd": fd, "umiLinux.dtb": dtb, PACKAGE["TEMPLATE"]: template(shim, fd, dtb),
        "AARCH64/UmiLinuxBoot.efi": bytes(app),
    }
    for name, data in files.items():
        (build / name).write_bytes(data)
    write_sums(build)
    return build, boot, native_sha, shim, fd, dtb


def write_sums(build):
    entries = []
    for path in sorted(build.rglob("*")):
        if path.is_file() and path.name != "SHA256SUMS":
            entries.append(f"{sha256(path.read_bytes()).hexdigest()}  {path.relative_to(build).as_posix()}\n")
    (build / "SHA256SUMS").write_text("".join(entries), encoding="utf-8")


def dtbo_fixture(target="/abl_ovf"):
    def compile_tree(source):
        return subprocess.run(["dtc", "-q", "-@", "-I", "dts", "-O", "dtb"],
                              input=source.encode(), capture_output=True, check=True).stdout

    base = compile_tree('/dts-v1/; / { quarantine: abl_ovf { status = "disabled"; }; live { status = "okay"; }; };')
    overlay = compile_tree('/dts-v1/; /plugin/; / { fragment@0 { target-path = "' + target +
                           '"; __overlay__ { test-value = <1>; }; }; };')
    table = struct.pack(">8I", 0xd7b7ab1e, 64 + len(overlay), 32, 32, 1, 32, 4096, 0)
    table += struct.pack(">8I", len(overlay), 64, 0, 0, 0, 0, 0, 0) + overlay
    return base, table


class EmbeddedBootTest(unittest.TestCase):
    @unittest.skipUnless(all(shutil.which(tool) for tool in ("dtc", "fdtget", "fdtput", "fdtoverlay")),
                         "requires device-tree-compiler")
    def test_dtbo_preflight(self):
        base, table = dtbo_fixture()
        result = PACKAGE["preflight_dtbo"](table, base)
        self.assertEqual(result["dtbo_sha256"], sha256(table).hexdigest())
        self.assertEqual(result["dtbo_index"], "all")
        _, unsafe = dtbo_fixture("/live")
        for invalid in (b"invalid", table[:-1], unsafe):
            with self.assertRaisesRegex(ValueError, "DTBO preflight failed"):
                PACKAGE["preflight_dtbo"](invalid, base)

    def test_wrap_and_reject_changes(self):
        shim, fd = firmware()
        dtb = b"\xd0\x0d\xfe\xed" + struct.pack(">I", 40) + bytes(32)
        native_dtb = dtb + b"native"
        original = template(shim, fd, dtb)
        with patch.dict(PACKAGE["PACK"], FAT_BYTES=4096):
            fat = b"F" * 4096
            image = PACKAGE["wrap"](original, fat, shim, fd, dtb, native_dtb)
            _, actual_fat, actual_dtb = PACKAGE["SECTIONS"](image)
            self.assertEqual((actual_fat, actual_dtb), (fat, native_dtb))
            self.assertEqual(struct.unpack_from("<Q", image, 1652)[0], 0x6100000)
            for args in ((original, fat[:-1], shim, fd, dtb, native_dtb),
                         (original, fat, shim, fd, dtb + b"x", native_dtb),
                         (original[:-1], fat, shim, fd, dtb, native_dtb),
                         (original, fat, shim, fd[:-1], dtb, native_dtb),
                         (original, fat, shim, fd, dtb, b"invalid")):
                with self.assertRaises(ValueError):
                    PACKAGE["wrap"](*args)

    def test_inputs_and_capacity(self):
        with tempfile.TemporaryDirectory() as tmp:
            build, boot, digest, *_ = build_fixture(Path(tmp))
            files, parts, metadata = PACKAGE["inputs"](build, boot, digest, ROOT)
            self.assertEqual(set(files), {"EFI/BOOT/BOOTAA64.EFI", "LINUX.EFI", "INITRD.GZ"})
            self.assertEqual(metadata["native_boot_sha256"], digest)
            self.assertNotEqual(parts[3], parts[4])
            self.assertEqual(metadata["boot_dtb_sha256"], sha256(parts[4]).hexdigest())
            with self.assertRaises(ValueError):
                PACKAGE["inputs"](build, boot, "0" * 64, ROOT)
            manifest = build / "overlay-manifest.json"
            original = manifest.read_bytes()
            for key, value in (("umi_ufs_handoff_identity", True), ("fnos_esp_uuid", ROOT),
                               ("umi_smmu_survey", True), ("runtime_reset", False)):
                data = json.loads(original)
                data[key] = value
                manifest.write_text(json.dumps(data), encoding="utf-8")
                write_sums(build)
                with self.assertRaisesRegex(ValueError, "without an ESP"):
                    PACKAGE["inputs"](build, boot, digest, ROOT)
            manifest.write_bytes(original)
            write_sums(build)
            (build / "BootShim.bin").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                PACKAGE["inputs"](build, boot, digest, ROOT)
        self.assertEqual(PACKAGE["records"](b"x", {}, 1)["boot.img"], b"x")
        for size in (0, -1):
            with self.assertRaises(ValueError):
                PACKAGE["records"](b"x", {}, size)
        with self.assertRaises(ValueError):
            PACKAGE["check_capacity"](bytes(1024**2 + 1), 1)

    def test_native_sections_use_one_verified_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            build, boot, native_sha, *_ = build_fixture(Path(tmp))
            expected_dtb = PACKAGE["SECTIONS"](boot.read_bytes())[2]
            payloads = PACKAGE["PACK"]["payloads"]

            def replace_after_payload(*args, **kwargs):
                files = payloads(*args, **kwargs)
                boot.write_bytes(b"replaced during packaging")
                return files

            with patch.dict(PACKAGE["PACK"], payloads=replace_after_payload):
                _, parts, metadata = PACKAGE["inputs"](build, boot, native_sha, ROOT)
            self.assertEqual(parts[4], expected_dtb)
            self.assertEqual(metadata["boot_dtb_sha256"], sha256(expected_dtb).hexdigest())
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                PACKAGE["inputs"](build, boot, native_sha, ROOT)

    @unittest.skipUnless(all(shutil.which(tool) for tool in
                             ("mkfs.fat", "fsck.fat", "mcopy", "mmd", "dtc", "fdtget", "fdtput", "fdtoverlay")),
                         "requires dosfstools, mtools and device-tree-compiler")
    def test_cli_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base, table = dtbo_fixture()
            dtbo = root / "dtbo.img"
            dtbo.write_bytes(table)
            build, boot, digest, *_ = build_fixture(root, base)
            output = root / "candidate"
            command = [sys.executable, "-B", str(HERE / "package-fnos-boot.py"), str(build), str(output),
                       "--fnos-boot", str(boot), "--fnos-boot-sha256", digest,
                       "--fnos-root-uuid", ROOT, "--boot-capacity-mib", "128", "--dtbo", str(dtbo)]
            subprocess.run(command, check=True)
            subprocess.run([*command, "--verify-only"], check=True)
            dtbo.write_bytes(b"invalid")
            self.assertNotEqual(subprocess.run([*command, "--verify-only"], capture_output=True).returncode, 0)
            dtbo.write_bytes(table)
            self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
            manifest = output / "manifest.json"
            original = manifest.read_bytes()
            manifest.write_text("{}")
            self.assertNotEqual(subprocess.run([*command, "--verify-only"], capture_output=True).returncode, 0)
            manifest.write_bytes(original)
            image = output / "boot.img"
            data = bytearray(image.read_bytes())
            data[576] ^= 1
            image.write_bytes(data)
            self.assertNotEqual(subprocess.run([*command, "--verify-only"], capture_output=True).returncode, 0)


if __name__ == "__main__":
    unittest.main()
