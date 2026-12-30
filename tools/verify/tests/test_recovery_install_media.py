# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


RECOVERY = Path(__file__).resolve().parents[3] / "distributions/fnos/recovery"
sys.path.insert(0, str(RECOVERY))
spec = importlib.util.spec_from_file_location("recovery_install_media", RECOVERY / "build-install-media.py")
media = importlib.util.module_from_spec(spec)
spec.loader.exec_module(media)


class RecoveryInstallMediaTests(unittest.TestCase):
    def exercise(self, scratch, build_bsp, valid=True):
        args = SimpleNamespace(iso=scratch / "official.iso", official=scratch / "source",
                               trial=scratch / "reference", firmware=scratch / "firmware.tar",
                               firmware_sha256="f" * 64, build_bsp=build_bsp,
                               raid_glibc=None, bluez_deb=None, regdb_deb=None)
        official = scratch / "official" if build_bsp else args.official
        trial = scratch / "trial" if build_bsp else args.trial
        archive = scratch / "trimfs.tgz"
        calls = []

        def make_slot():
            slot = official / "slot"
            slot.mkdir(parents=True)
            dtb = slot / "umi.dtb"
            dtb.write_bytes(b"board tree")
            (slot / "boot.json").write_text(json.dumps({"files": {"umi.dtb": {"sha256": media.sha(dtb)}}}))
            (official / "audit.json").write_text(json.dumps({"trimfs_sha256": "locked" if valid else "other"}))

        def stage(iso, output, lock):
            self.assertEqual((iso, output), (args.iso, archive))
            self.assertEqual(lock["trimfs_sha256"], "locked")
            archive.write_bytes(b"verified archive")
            calls.append("verify ISO")
            return {"version": "1.2.1011"}

        def script(name, *argv):
            calls.append(name)
            if name == "build-umi-official.py":
                self.assertTrue(archive.is_file())
                self.assertEqual(argv, (archive, args.official, args.trial, official,
                                        "--firmware-archive", args.firmware, "--firmware-sha256",
                                        args.firmware_sha256))
                make_slot()
            elif name == "prepare-umi-trial.py":
                self.assertEqual(argv, (args.official, trial))
            elif name == "native-rootfs.py":
                self.assertEqual(argv[:4], ("prepare", scratch / "root", archive, args.firmware))
            elif name == "install-umi-uboot-trial-rootfs.py":
                root, built, slot, bundle, uuid = argv
                self.assertEqual((root, built, bundle), (scratch / "root", official, trial))
                self.assertEqual(json.loads((slot / "boot.json").read_text())["root_uuid"], uuid)
                metadata = root / "etc/umi-build/uboot-trial-image.json"
                metadata.parent.mkdir(parents=True)
                metadata.write_text(json.dumps({"release": "6.18.18.c1193-trim", "slot_digest": "test"}))
            else:
                self.fail(f"Unexpected staging command {name}")

        def image(command, *, env, check):
            calls.append("assemble Btrfs")
            self.assertEqual(command[3], "btrfs")
            self.assertEqual(env["UMI_NATIVE_BTRFS"], "1")
            self.assertTrue(check)
            with command[-1].open("wb") as stream:
                stream.truncate(128 << 20)

        if not build_bsp:
            make_slot()
        start = ["verify ISO"]
        if build_bsp:
            start += ["build-umi-official.py", "prepare-umi-trial.py"]
        with (patch.object(media, "project_source", return_value={"commit": "base"}),
              patch.object(media, "read_lock", return_value={"trimfs_sha256": "locked"}),
              patch.object(media, "stage_iso", side_effect=stage),
              patch.object(media, "script", side_effect=script),
              patch.object(media.subprocess, "run", side_effect=image)):
            if not valid:
                with self.assertRaisesRegex(ValueError, "locked ISO archive"):
                    media.assemble(args, scratch)
                self.assertEqual(calls, start)
                return
            path, record = media.assemble(args, scratch)
        self.assertEqual(calls, start + ["native-rootfs.py", "install-umi-uboot-trial-rootfs.py", "assemble Btrfs"])
        self.assertEqual(record["image"], {"bytes": 128 << 20, "sha256": media.sha(path)})
        self.assertEqual(record["official_audit_sha256"], media.sha(official / "audit.json"))

    def test_verified_iso_builds_or_uses_prebuilt_bsp(self):
        for build_bsp in (False, True):
            with self.subTest(build_bsp=build_bsp), tempfile.TemporaryDirectory() as directory:
                self.exercise(Path(directory), build_bsp)

    def test_wrong_archive_in_bsp_audit_stops_before_rootfs(self):
        with tempfile.TemporaryDirectory() as directory:
            self.exercise(Path(directory), build_bsp=True, valid=False)
