# SPDX-License-Identifier: GPL-2.0-only
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(HERE), *sys.path]):
    import umi_ota_health as health
    import umi_ota_trial as ota
    import umi_uboot_initrd as initrd

SLOT = "a" * 64
RELEASE = "6.18.18.c1275-trim"


class GuardTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.guard = self.base / "guard"

    @unittest.skipUnless(os.name == "posix", "needs Linux request device interface")
    def test_firmware_negotiation_and_request_readback(self):
        trial = ota.trial
        manifest = b"header" + bytes(range(32))
        for args, magic in [("", b"UMITRY01"), ("umi.request=20", b"UMITRY01"),
                            ("umi.request=2 rootwait", b"UMITRY02")]:
            expected = magic + manifest[-32:]
            with self.subTest(args=args), patch.object(Path, "read_text", return_value=args), \
                    patch.object(Path, "read_bytes", side_effect=[trial.REG, b"", trial.REG, b""]), \
                    patch.object(os, "sysconf", return_value=4096), patch.object(os, "close"), \
                    patch.object(os, "open", return_value=5), \
                    patch.object(os, "write", return_value=40) as write, \
                    patch.object(os, "read", side_effect=[expected, b"bad"]):
                trial.arm(manifest)
                write.assert_called_once_with(5, expected)
                with self.assertRaises(trial.TrialArmError) as failed:
                    trial.arm(manifest)
                self.assertTrue(failed.exception.written)

    def test_legacy_firmware_keeps_queue_before_build(self):
        queue = self.base / "requested"
        queue.write_text(RELEASE)
        params = ota.trial.boot_parameters(f"umi.policy=trial1 umi.slot={SLOT}")
        with patch.multiple(ota, DIR=self.base, QUEUE=queue), \
                patch.dict(ota.SLOT, output=lambda *_: "1 reboot.target start waiting",
                           build_lock=tempfile.TemporaryDirectory, build=Mock()), \
                patch.object(ota, "running", return_value=(params, "root", "old")), \
                patch.object(ota.trial, "read_slot", return_value=(bytes.fromhex(SLOT), "old")):
            with self.assertRaisesRegex(ValueError, "umi.request=2"):
                ota.stage()
            ota.SLOT["build"].assert_not_called()
            self.assertEqual(queue.read_text(), RELEASE)

    def test_guard_disarmed_only_after_successful_commit(self):
        (self.base / "trial.bin").touch()
        report = self.base / "trial.json"
        report.write_text(json.dumps({"guard": 1, "release": RELEASE, "slot": SLOT,
                                      "bsp": {"modules": {}}, "volumes": {}}))
        params = {"umi.slot": SLOT, "umi.trial": SLOT}
        self.guard.write_text(SLOT)
        watchdog = self.base / "watchdog"
        read = Path.read_text

        def read_attr(path):
            if path.name == "identity":
                return "qcom_wdt"
            if path.name == "state":
                self.assertEqual(watchdog.read_bytes(), b"V")
                return "inactive"
            value = read(path)
            return "idle" if path == self.guard and value == "- " + SLOT + "\n" else value

        def commit(*args):
            self.assertEqual(read(self.guard), "! " + SLOT + "\n")
            self.assertEqual(watchdog.read_bytes(), b"")
            return "confirmed"

        with patch.multiple(ota, DIR=self.base, REPORT=report, GUARD=self.guard), \
                patch.object(ota, "running", return_value=(params, "root", RELEASE)), \
                patch.object(ota, "installed"), patch.object(ota.status, "publish"), \
                patch.object(health, "wait"), patch.object(Path, "read_text", read_attr), \
                patch.object(ota, "open", create=True, side_effect=lambda *a, **k: watchdog.open("wb")), \
                patch.object(ota.trial, "finish", side_effect=OSError) as finish:
            # Expiry wins the race after the last read but before commit starts.
            with patch.object(Path, "write_text", side_effect=OSError(16, "busy")):
                with self.assertRaises(OSError):
                    ota.confirm()
                finish.assert_not_called()
                self.assertEqual(watchdog.read_bytes(), b"")
            with self.assertRaises(OSError):
                ota.confirm()
            self.assertEqual(read(self.guard), "! " + SLOT + "\n")
            self.assertEqual(watchdog.read_bytes(), b"")
            self.guard.write_text(SLOT)
            finish.side_effect = commit
            ota.confirm()
            self.assertEqual(read(self.guard), "- " + SLOT + "\n")

    @unittest.skipUnless(os.name == "posix", "needs a POSIX shell")
    def test_actual_init_hook_arms_only_matching_trial(self):
        init = self.base / "init"
        init.write_bytes(b"#!/bin/sh\nload_modules\necho proceed\n")
        initrd.install_trial_guard(self.base)
        script = init.read_text().replace("/sys/class/misc/umi-trial-request/guard", str(self.guard))
        script = script.replace("/proc/cmdline", str(self.base / "cmdline"))
        script = script.replace("/dev/kmsg", str(self.base / "log"))
        # The real sysfs attribute returns just the digest, without the command prefix.
        script = script.replace('$(cat "$guard")', '$(cut -c3- "$guard")')
        script = 'load_modules() { :; }\nreboot() { echo rollback; }\n' + script
        stable = f"umi.policy=trial1 umi.slot={SLOT}"
        for cmd, expected, armed in (
            (stable, "proceed", False),
            (stable + " umi.trial=" + SLOT, "proceed", True),
            (stable + " umi.trial=" + "b" * 64, "rollback", False),
            ("umi.trial=" + SLOT, "rollback", False),
        ):
            self.guard.unlink(missing_ok=True)
            (self.base / "cmdline").write_text(cmd)
            result = subprocess.run(["sh", "-c", script], text=True, capture_output=True)
            self.assertEqual(result.stdout.strip(), expected)
            self.assertEqual(self.guard.exists(), armed)
            if armed:
                self.assertEqual(self.guard.read_text(), "+ " + SLOT + "\n")

    def test_incompatible_or_repeated_init_fails_before_publication(self):
        for body in (b"", b"\nload_modules\n\nload_modules\n",
                     b"umi-trial-request/guard\nload_modules\n"):
            (self.base / "init").write_bytes(body)
            with self.assertRaises(ValueError):
                initrd.install_trial_guard(self.base)

    def test_wrong_deadline_never_promotes(self):
        (self.base / "trial.bin").touch()
        report = self.base / "trial.json"
        report.write_text(json.dumps({"guard": 1, "release": RELEASE, "slot": SLOT}))
        params = {"umi.slot": SLOT, "umi.trial": SLOT}
        with patch.multiple(ota, DIR=self.base, REPORT=report, GUARD=self.guard), \
                patch.object(ota, "running", return_value=(params, "root", RELEASE)), \
                patch.object(ota, "installed"), patch.object(ota.trial, "finish") as finish:
            for state in ("idle", "expired", "b" * 64):
                self.guard.write_text(state)
                with self.assertRaisesRegex(ValueError, "deadline"):
                    ota.confirm()
            finish.assert_not_called()

    def test_expiry_during_health_checks_blocks_promotion(self):
        (self.base / "trial.bin").touch()
        report = self.base / "trial.json"
        report.write_text(json.dumps({"guard": 1, "release": RELEASE, "slot": SLOT,
                                      "bsp": {"modules": {}}, "volumes": {}}))
        self.guard.write_text(SLOT)
        params = {"umi.slot": SLOT, "umi.trial": SLOT}
        with patch.multiple(ota, DIR=self.base, REPORT=report, GUARD=self.guard), \
                patch.object(ota, "running", return_value=(params, "root", RELEASE)), \
                patch.object(ota, "installed"), patch.object(ota.status, "publish"), \
                patch.object(health, "wait", side_effect=lambda *_: self.guard.write_text("expired")), \
                patch.object(ota.trial, "finish") as finish:
            with self.assertRaisesRegex(ValueError, "expired during"):
                ota.confirm()
            finish.assert_not_called()

    def test_diagnostic_failure_cannot_suppress_reboot(self):
        (self.base / "trial.bin").touch()
        with patch.object(sys, "argv", ["trial", "confirm"]), patch.object(ota, "DIR", self.base), \
                patch.object(ota, "confirm", side_effect=TimeoutError), \
                patch.object(Path, "read_text", return_value="umi.trial=" + SLOT), \
                patch.object(ota.status, "publish", side_effect=OSError("I/O")), \
                patch.object(subprocess, "run") as run, self.assertRaises(OSError):
            ota.main()
        run.assert_called_once_with(["systemctl", "--no-block", "reboot"], check=True, timeout=10)


class VolumeTests(unittest.TestCase):
    def test_zfs_uses_pool_dataset_and_bind_root(self):
        info = Mock()
        info.read_text.return_value = ("1 0 0:2 / / rw - btrfs /dev/root rw\n"
                                       "2 1 0:3 / /vol1 rw - zfs data rw\n")
        fstab = Mock()
        fstab.read_text.return_value = ""
        with patch.object(subprocess, "check_output", side_effect=["data/fs", "23", "45"]):
            expected = health.snapshot(info, fstab)
        self.assertEqual(expected["/vol1"]["uuid"], "zfs:23:45")
        for source, pool, dataset, ok in [
            ("data/fs", "23", "45", True), ("data/fs", "24", "45", False),
            ("data/fs", "23", "46", False), ("data/fs[/other]", "23", "45", False),
            ("data/fs", "23", "-", False),
        ]:
            with patch.object(subprocess, "check_output", side_effect=[source, pool, dataset]), \
                    patch.object(os, "statvfs", create=True, return_value=Mock(f_flag=0)), \
                    patch.object(os, "ST_RDONLY", 1, create=True), patch.object(os, "scandir"):
                self.assertEqual(health.volumes_ready(expected, info), ok)
