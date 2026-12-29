"""Offline Umi staging policy tests (not a physical boot test)."""
import importlib.util
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tarfile
import runpy
import tempfile
import unittest
from unittest.mock import patch

scripts = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(scripts))
import native_rootfs_base as base
import native_rootfs_firmware as firmware_policy
import native_rootfs_services as services
import native_rootfs_webdav as webdav_config

spec = importlib.util.spec_from_file_location("native_rootfs", scripts / "native-rootfs.py")
native = importlib.util.module_from_spec(spec)
spec.loader.exec_module(native)
overlay = scripts.parents[2] / "devices/xiaomi/umi/rootfs-overlay"
reconcile = runpy.run_path(str(overlay / "usr/local/libexec/umi-reconcile-module-loads"))


class NativeRootfsTests(unittest.TestCase):
    def test_module_policy_matches_locked_fnOS_donor_requests(self):
        self.assertEqual(services.DONOR_MODULE_REQUESTS["etc/modules"],
                         ("msr", "ftv310_vpu_driver", "ftg340", "ftd330-drm-dc"))

    def test_wsdd2_policy_uses_the_locked_fnOS_executable_path(self):
        self.assertEqual(services.WSD_DAEMON, "usr/trim/bin/wsdd2")
        self.assertEqual(services.WSD_CONFIG,
                         "[Service]\nExecStart=\nExecStart=/usr/trim/bin/wsdd2 -4\n")

    def test_module_policy_only_lists_files_in_the_locked_fnOS_donor(self):
        self.assertEqual(set(services.DONOR_MODULE_REQUESTS), {
            "etc/modules",
            "etc/modules-load.d/trim-fullconenat-nft.conf",
            "etc/modules-load.d/trim-phytium-d3000m-drivers.conf",
            "etc/modules-load.d/trim-zfs.conf",
        })

    def test_verify_source_cli_does_not_require_uuid_argument(self):
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / "missing-trimfs.tgz"
            result = subprocess.run(
                [sys.executable, "-B", str(scripts / "native-rootfs.py"),
                 "verify-source", str(archive)],
                capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Native fnOS RootFS:", result.stderr)
            self.assertNotIn("AttributeError", result.stderr)

    def test_webdav_config_initialization_preserves_existing_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            config = root / webdav_config.WEB_DAV_CONFIG
            config.parent.mkdir(parents=True)
            webdav_config.initialize_webdav_config(root)
            self.assertEqual(config.read_text(), webdav_config.WEB_DAV_DEFAULT)
            config.write_text("[server]\nhttps = true\n")
            webdav_config.initialize_webdav_config(root)
            self.assertEqual(config.read_text(), "[server]\nhttps = true\n")
            config.unlink()
            config.symlink_to("missing")
            with self.assertRaisesRegex(ValueError, "Unexpected WebDAV configuration"):
                webdav_config.initialize_webdav_config(root)

    def test_bluez_archive_digest_fails_before_staging_or_running_package(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            root = work / "staging"
            for entry in ("usr/sbin",):
                (root / entry).mkdir(parents=True, exist_ok=True)
            archive = work / "bad-bluez.deb"
            archive.write_bytes(b"not the pinned Debian package")
            with patch.object(native.subprocess, "run") as run:
                with self.assertRaisesRegex(ValueError, "BlueZ ARM64 archive SHA-256 mismatch"):
                    base.install_bluez(root, archive)
            run.assert_not_called()
            self.assertTrue((root / "tmp").is_dir())
            self.assertTrue((root / "run").is_dir())
            self.assertTrue((root / "var/log/dpkg.log").is_file())
            self.assertTrue((root / "dev").is_dir())
            for entry in ("tmp", "run", "dev", "usr/sbin"):
                self.assertEqual(list((root / entry).iterdir()), [])

    def test_nfs_preserves_state_and_configured_server(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            state = root / "var/lib/nfs/state"
            state.parent.mkdir(parents=True)
            state.write_bytes(b"\x09\x00\x00\x00")
            want = root / "etc/systemd/system/multi-user.target.wants/nfs-server.service"
            want.parent.mkdir(parents=True)
            want.symlink_to("/lib/systemd/system/nfs-server.service")
            (root / "etc/exports").write_text("/files localhost(ro)\n")
            services.prepare_nfs(root)
            self.assertTrue(want.is_symlink())
            self.assertEqual(state.read_bytes(), b"\x09\x00\x00\x00")
            (root / "etc/exports").write_text("")
            (root / "etc/exports.d").mkdir()
            (root / "etc/exports.d/share.exports").write_text("/files localhost(ro)\n")
            services.prepare_nfs(root)
            self.assertTrue(want.is_symlink())

    def test_bluez_checks_donor_command_before_disabling_experimental_plugins(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "etc/systemd/system").mkdir(parents=True)
            unit = root / "usr/lib/systemd/system/bluetooth.service"
            unit.parent.mkdir(parents=True)
            unit.write_text("ExecStart=/custom\n")
            with self.assertRaisesRegex(ValueError, "BlueZ"):
                base.configure_bluez(root)
            unit.write_text("ExecStart=/usr/libexec/bluetooth/bluetoothd\n")
            config_dir = root / "etc/bluetooth"
            config_dir.mkdir(parents=True)
            chmod_calls = []
            with patch.object(Path, "chmod", autospec=True,
                              side_effect=lambda target, mode: chmod_calls.append((target, mode))):
                base.configure_bluez(root)
            self.assertIn((config_dir, 0o555), chmod_calls)
            self.assertIn("--noplugin=sap,vcp,mcp,bap", (root / native.BLUEZ_DROPIN).read_text())

    def test_docker_socket_enablement_rejects_an_unreviewed_target(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            want = root / services.DOCKER_SOCKET_ENABLEMENT
            want.parent.mkdir(parents=True)
            want.symlink_to("/etc/systemd/system/docker.socket")
            with self.assertRaisesRegex(ValueError, "Docker socket enablement changed"):
                services.remove_docker_socket_autoactivation(root)

    @unittest.skipUnless(getattr(os, "geteuid", lambda: -1)() == 0, "module policy checks root-owned files")
    def test_post_ota_reconciliation_preserves_unknown_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            modules = root / "etc/modules"
            phytium = root / "etc/modules-load.d/trim-phytium-d3000m-drivers.conf"
            phytium.parent.mkdir(parents=True)
            unrelated = phytium.parent / "local.conf"
            unrelated.write_bytes(b"local_driver\n")
            donor_modules = b"# vendor\nmsr\nftv310_vpu_driver\nftg340\nftd330-drm-dc\n"
            modules.write_bytes(donor_modules)
            phytium.write_bytes(b"phytium_npu_heap\nnew_driver\n")
            with self.assertRaisesRegex(ValueError, "requests changed"):
                reconcile["plan"](root, services.DONOR_MODULE_REQUESTS)
            self.assertEqual(modules.read_bytes(), donor_modules)
            self.assertEqual(phytium.read_bytes(), b"phytium_npu_heap\nnew_driver\n")
            phytium.write_bytes(b"phytium_npu_heap\n")
            changes = reconcile["plan"](root, services.DONOR_MODULE_REQUESTS)
            self.assertEqual(set(changes), {modules, phytium})
            self.assertEqual(modules.read_bytes(), donor_modules)
            for path, change in changes.items():
                reconcile["replace"](path, *change)
            self.assertEqual(modules.read_bytes(),
                             b"# vendor\n# Umi: msr\n# Umi: ftv310_vpu_driver\n"
                             b"# Umi: ftg340\n# Umi: ftd330-drm-dc\n")
            self.assertEqual(phytium.read_bytes(), b"# Umi: phytium_npu_heap\n")
            self.assertEqual(unrelated.read_bytes(), b"local_driver\n")
            self.assertEqual(reconcile["plan"](root, services.DONOR_MODULE_REQUESTS), {})

    def test_qca6390_firmware_must_be_complete_and_cannot_include_other_chips(self):
        for paths, error in (
            (firmware_policy.REQUIRED_FIRMWARE - {"qca/htnv20.bin"}, "Firmware bundle missing"),
            (firmware_policy.REQUIRED_FIRMWARE - {firmware_policy.VENUS_FIRMWARE}, "Firmware bundle missing"),
            (firmware_policy.REQUIRED_FIRMWARE | {"qca/hpbtfw21.tlv"}, "Unexpected firmware path"),
        ):
            with self.subTest(paths=paths), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                firmware = root / "firmware.tar"
                with tarfile.open(firmware, "w") as archive:
                    for path in sorted(paths):
                        member = tarfile.TarInfo(path)
                        member.size = 3
                        archive.addfile(member, io.BytesIO(b"abc"))
                with self.assertRaisesRegex(ValueError, error):
                    firmware_policy.install_firmware(root, firmware, native.digest(firmware, "sha256"))

    def test_zap_precedence_and_runtime_digest(self):
        image = bytearray(156)
        image[:6] = b"\x7fELF\x01\x01"
        struct.pack_into("<I", image, 28, 52)
        struct.pack_into("<HH", image, 42, 32, 3)
        struct.pack_into("<8I", image, 52, 0, 0, 0, 0, 148, 0, 0, 0)
        struct.pack_into("<8I", image, 84, 0, 148, 0, 0, 4, 4, 2 << 24, 0)
        struct.pack_into("<8I", image, 116, 1, 152, 0, 0, 4, 4, 0, 0)
        for generic, umi in ((True, False), (False, True), (True, True)):
            with self.subTest(generic=generic, umi=umi), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp).resolve()
                (root / "etc").mkdir()
                files = {name: b"generic" for name in firmware_policy.REQUIRED_FIRMWARE}
                if not generic:
                    del files[firmware_policy.ZAP_RUNTIME]
                if umi:
                    files[firmware_policy.ZAP_UMI] = image
                bundle = root / "test.tar"
                with tarfile.open(bundle, "w") as archive:
                    for path, data in files.items():
                        member = tarfile.TarInfo(path)
                        member.size = len(data)
                        archive.addfile(member, io.BytesIO(data))
                firmware_policy.install_firmware(root, bundle, native.digest(bundle, "sha256"))
                record = json.loads((root / "etc/umi-build/firmware.json").read_text())
                source = firmware_policy.ZAP_UMI if umi else firmware_policy.ZAP_RUNTIME
                self.assertEqual(record["zap_source"], source)
                installed = root / "usr/lib/firmware" / firmware_policy.ZAP_RUNTIME
                self.assertEqual(installed.read_bytes(), files[source])
                self.assertEqual(record["files"][source], native.digest(installed, "sha256"))
        member = tarfile.TarInfo(firmware_policy.ZAP_UMI)
        member.size = len(image) - 1
        archive = unittest.mock.Mock(spec=tarfile.TarFile)
        archive.extractfile.return_value = io.BytesIO(image[:-1])
        with self.assertRaisesRegex(ValueError, "all segments"):
            firmware_policy.check_umi_zap(archive, member)

    def test_known_rejected_zap_is_not_staged(self):
        import hashlib
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = root / "test.tar"
            with tarfile.open(bundle, "w") as archive:
                for name in firmware_policy.REQUIRED_FIRMWARE:
                    member = tarfile.TarInfo(name)
                    member.size = 3
                    archive.addfile(member, io.BytesIO(b"bad"))
            with patch.object(firmware_policy, "ZAP_PAS_REJECTED", hashlib.sha256(b"bad").hexdigest()):
                with self.assertRaisesRegex(ValueError, "known PAS-rejected"):
                    firmware_policy.install_firmware(root, bundle, native.digest(bundle, "sha256"))
            self.assertFalse((root / "usr/lib/firmware").exists())

    def test_audio_firmware_requires_stock_mdt_and_complete_split_segments(self):
        header = bytearray(52 + 2 * 32)
        header[:6] = b"\x7fELF\x01\x01"
        struct.pack_into("<I", header, 28, 52)
        struct.pack_into("<HH", header, 42, 32, 2)
        struct.pack_into("<8I", header, 52 + 32, 1, 4096, 0, 0, 8, 16, 0, 0)
        blob = {path: b"base" for path in firmware_policy.REQUIRED_FIRMWARE}
        for mdt, segment, error in (
            (None, None, "requires stock Umi firmware"),
            (b"bad!" * 20, None, "Invalid Umi ADSP ELF32"),
            (header, None, "Missing or truncated"),
            (header, b"1234", "Missing or truncated"),
            (header, b"12345678", None),
        ):
            with self.subTest(error=error, segment=segment), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / "etc").mkdir()
                archive_path = root / "firmware.tar"
                assets = dict(blob)
                if mdt:
                    assets[firmware_policy.UMI_ADSP] = mdt
                if segment:
                    assets[firmware_policy.UMI_ADSP_PREFIX + ".b01"] = segment
                with tarfile.open(archive_path, "w") as archive:
                    for path, data in assets.items():
                        member = tarfile.TarInfo(path)
                        member.size = len(data)
                        archive.addfile(member, io.BytesIO(data))
                sha256 = native.digest(archive_path, "sha256")
                if error:
                    with self.assertRaisesRegex(ValueError, error):
                        firmware_policy.install_firmware(root, archive_path, sha256, audio=True)
                    self.assertFalse((root / "usr/lib/firmware").exists())
                else:
                    firmware_policy.install_firmware(root, archive_path, sha256, audio=True)
                    self.assertEqual((root / "usr/lib/firmware" / firmware_policy.UMI_ADSP).read_bytes(), header)

    def test_untrusted_firmware_member_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            firmware = root / "bad.tar"
            with tarfile.open(firmware, "w") as archive:
                member = tarfile.TarInfo("qcom/../../outside")
                member.size = 3
                archive.addfile(member, io.BytesIO(b"bad"))
            with self.assertRaisesRegex(ValueError, "Unexpected firmware path"):
                firmware_policy.install_firmware(root, firmware, native.digest(firmware, "sha256"))
