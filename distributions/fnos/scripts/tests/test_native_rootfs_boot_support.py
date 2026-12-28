"""Offline tests for Umi boot-time fnOS support files."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

scripts = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(scripts))
import native_rootfs_base as base
import native_rootfs_services as services

spec = importlib.util.spec_from_file_location("native_rootfs", scripts / "native-rootfs.py")
native = importlib.util.module_from_spec(spec)
spec.loader.exec_module(native)
overlay = scripts.parents[2] / "devices/xiaomi/umi/rootfs-overlay"


class NativeRootfsBootSupportTests(unittest.TestCase):
    def test_uboot_kernel_postinst_hook_is_declared_executable(self):
        self.assertEqual(native.NATIVE_SUPPORT_FILES["etc/kernel/postinst.d/zz-umi-uboot-slot"], 0o755)

    def test_ifupdown_has_loopback_only_config_for_networkmanager_host(self):
        path = "etc/network/interfaces"
        self.assertEqual(native.NATIVE_SUPPORT_FILES[path], 0o644)
        self.assertEqual(
            (overlay / path).read_text(),
            "# Umi networking is managed by NetworkManager and the USB setup units.\n"
            "# Keep ifupdown's legacy service limited to the loopback interface.\n"
            "auto lo\n"
            "iface lo inet loopback\n"
            "\n"
            "source-directory /etc/network/interfaces.d\n",
        )

    def test_usb_network_link_matches_stable_controller_path(self):
        path = "etc/systemd/network/10-umi-usb-setup.link"
        self.assertIn(path, native.CONSOLE_FILES)
        self.assertEqual(
            (overlay / path).read_text(),
            "# SPDX-License-Identifier: GPL-2.0-only\n"
            "[Match]\n"
            "Path=platform-a600000.usb\n"
            "\n"
            "[Link]\n"
            "NamePolicy=keep\n"
            "Name=umiusb0\n",
        )

    def test_qcom_watchdog_reboot_and_shutdown_timeouts_fit_driver_limit(self):
        path = "etc/systemd/system.conf.d/90-umi-watchdog.conf"
        self.assertEqual(native.NATIVE_SUPPORT_FILES[path], 0o644)
        self.assertEqual(
            (overlay / path).read_text(),
            "# SPDX-License-Identifier: GPL-2.0-only\n"
            "# qcom_wdt reports max_timeout=32. Keep PID1 reboot watchdog requests in range.\n"
            "[Manager]\n"
            "RebootWatchdogSec=30s\n"
            "ShutdownWatchdogSec=30s\n",
        )

    def test_early_clock_restore_is_required_before_journald(self):
        service = "etc/systemd/system/umi-restore-clock.service"
        save_service = "etc/systemd/system/umi-save-clock.service"
        dropin = "etc/systemd/system/systemd-journald.service.d/90-umi-clock-restore.conf"
        script = "usr/local/sbin/umi-restore-clock"
        save_script = "usr/local/sbin/umi-save-clock"
        self.assertEqual(native.NATIVE_SUPPORT_FILES[service], 0o644)
        self.assertEqual(native.NATIVE_SUPPORT_FILES[save_service], 0o644)
        self.assertEqual(native.NATIVE_SUPPORT_FILES[dropin], 0o644)
        self.assertEqual(native.NATIVE_SUPPORT_FILES[script], 0o755)
        self.assertEqual(native.NATIVE_SUPPORT_FILES[save_script], 0o755)
        dispatcher = "etc/NetworkManager/dispatcher.d/90-umi-usb-network"
        self.assertEqual(native.NATIVE_SUPPORT_FILES[dispatcher], 0o755)
        self.assertIn("Before=systemd-journald.service", (overlay / service).read_text())
        self.assertIn("ExecStop=/usr/local/sbin/umi-save-clock", (overlay / save_service).read_text())
        self.assertIn("Conflicts=shutdown.target", (overlay / save_service).read_text())
        self.assertIn(
            "Before=systemd-timesyncd.service systemd-journald.service shutdown.target",
            (overlay / save_service).read_text(),
        )
        self.assertIn("After=umi-restore-clock.service", (overlay / dropin).read_text())
        self.assertNotIn("ExecStopPost=/usr/local/sbin/umi-save-clock", (overlay / dropin).read_text())
        self.assertIn("date -u --set=", (overlay / script).read_text())
        self.assertIn(
            "systemctl --no-block restart umi-usb-network.service",
            (overlay / dispatcher).read_text(),
        )

    def test_tmpfiles_seeds_networkmanager_resolver_target_for_early_services(self):
        path = "etc/tmpfiles.d/10-umi-networkmanager-resolv.conf"
        self.assertEqual(native.NATIVE_SUPPORT_FILES[path], 0o644)
        self.assertEqual(
            (overlay / path).read_text(),
            "# SPDX-License-Identifier: GPL-2.0-only\n"
            "# /etc/resolv.conf points here before NetworkManager has received DNS settings.\n"
            "# Seed a valid empty file so early OVS and Avahi startup can open the symlink.\n"
            "d /run/NetworkManager 0755 root root -\n"
            "f /run/NetworkManager/resolv.conf 0644 root root -\n",
        )

    def test_conntrack_timeout_netlink_hook_loads_before_fn_os_firewall_policy(self):
        path = "etc/modules-load.d/90-umi-netfilter-cttimeout.conf"
        self.assertEqual(native.NATIVE_SUPPORT_FILES[path], 0o644)
        self.assertEqual((overlay / path).read_text(), "nfnetlink_cttimeout\n")

    def test_pnfs_blocklayout_module_loads_for_blkmapd_rpc_pipe(self):
        path = "etc/modules-load.d/91-umi-nfs-blocklayout.conf"
        self.assertEqual(native.NATIVE_SUPPORT_FILES[path], 0o644)
        self.assertEqual((overlay / path).read_text(), "blocklayoutdriver\n")

    def test_nut_driver_enumerator_skips_unconfigured_ups(self):
        dropin = services.NATIVE_SERVICE_POLICY[
            "usr/lib/systemd/system/nut-driver-enumerator.service"
        ][1]
        self.assertIn("MODE:-none", dropin)
        self.assertIn("/etc/nut/ups.conf", dropin)
        self.assertIn("ExecCondition=/usr/bin/grep -Eq", dropin)

    def test_trial_kernel_headers_are_kept_while_other_donor_headers_are_removed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            kept = root / "usr/src" / base.TRIAL_KERNEL_HEADERS
            stale = root / "usr/src/linux-headers-old"
            kept.mkdir(parents=True)
            stale.mkdir()
            link = kept / "scripts/kernel-package-postprocess.sh"
            link.parent.mkdir()
            try:
                link.symlink_to(root / "outside-builder-script.sh")
            except OSError:
                link = None
            base.preserve_trial_kernel_headers(root)
            self.assertTrue(kept.is_dir())
            self.assertFalse(stale.exists())
            if link is not None:
                self.assertFalse(link.exists() or link.is_symlink())

    def test_missing_trial_kernel_headers_fail_image_preparation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "usr/src/linux-headers-old").mkdir(parents=True)
            with self.assertRaisesRegex(ValueError, "c1193 headers required by U-Boot OTA"):
                base.preserve_trial_kernel_headers(root)
