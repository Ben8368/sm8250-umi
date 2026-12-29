# SPDX-License-Identifier: GPL-2.0-only
"""Test rootfs staging and vendor userland preservation."""
import importlib.util
import io
import json
from pathlib import Path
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
import native_rootfs_rpc as rpc
import native_rootfs_services as services
import native_rootfs_webdav as webdav_config

spec = importlib.util.spec_from_file_location("native_rootfs", scripts / "native-rootfs.py")
native = importlib.util.module_from_spec(spec)
spec.loader.exec_module(native)
overlay = scripts.parents[2] / "devices/xiaomi/umi/rootfs-overlay"
reconcile = runpy.run_path(str(overlay / "usr/local/libexec/umi-reconcile-module-loads"))


class RootfsStagingTests(unittest.TestCase):
    def test_early_api_mountpoints_are_created_and_not_replaced_by_links(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            native.ensure_early_api_mountpoints(root)
            for name in native.EARLY_API_MOUNTPOINTS:
                path = root / name
                self.assertTrue(path.is_dir())
                self.assertFalse(path.is_symlink())
                self.assertEqual(path.stat().st_mode & 0o777, 0o555)

            (root / "proc").rmdir()
            (root / "proc").symlink_to("tmp", target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "Invalid early API filesystem mountpoint: /proc"):
                native.ensure_early_api_mountpoints(root)

    def test_prepare_rejects_device_bluetooth_address_file_or_dangling_link(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            address = root / native.BLUETOOTH_ADDRESS_FILE
            address.parent.mkdir()
            address.touch(mode=0o600)
            for link in (False, True):
                with self.subTest(link=link):
                    if link:
                        address.unlink()
                        address.symlink_to("missing")
                    with self.assertRaisesRegex(ValueError, "Bluetooth address file.*staging image"):
                        native.configure(root, {}, {}, "")

    def test_prepare_preserves_vendor_userspace_and_drops_donor_mounts(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            root = work / "staging"
            for name in ("etc/systemd/system", "etc/initramfs-tools", "etc/apt", "etc/pam.d",
                         "usr/lib/systemd/system", "usr/lib/aarch64-linux-gnu/security",
                         "usr/lib/modules/old", "var/lib/dpkg",
                         "usr/trim/etc", "usr/src/linux-headers-old",
                         f"usr/src/{base.TRIAL_KERNEL_HEADERS}/include/generated",
                         "boot/extlinux", "root", "etc/kernel/postinst.d"):
                (root / name).mkdir(parents=True)
            for name in (native.CONSOLE_FILES | native.NATIVE_SUPPORT_FILES):
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((overlay / name).read_bytes())
            legacy_rule = root / native.LEGACY_USB_GETTY_RULE
            legacy_rule.parent.mkdir(parents=True, exist_ok=True)
            legacy_rule.write_bytes((overlay / native.LEGACY_USB_GETTY_RULE).read_bytes())
            for tool in ("usr/sbin/dnsmasq", "usr/sbin/NetworkManager", "usr/bin/nmcli",
                         "usr/bin/docker", "usr/bin/dockerd", "usr/bin/docker-proxy", "usr/bin/python3.11",
                         "usr/bin/python3", "usr/bin/sudo", "usr/sbin/wpa_supplicant"):
                executable = root / tool
                executable.parent.mkdir(parents=True, exist_ok=True)
                executable.touch(mode=0o755)
            (root / "usr/bin/sudo").chmod(0o4755)
            ca = root / "etc/ssl/certs/ca-certificates.crt"
            ca.parent.mkdir(parents=True, exist_ok=True)
            ca.write_text("test CA bundle")
            donor_getty_want = root / services.DONOR_GETTY_WANT
            donor_getty_want.parent.mkdir(parents=True, exist_ok=True)
            donor_getty_want.symlink_to("/lib/systemd/system/serial-getty@.service")
            docker_socket_want = root / services.DOCKER_SOCKET_ENABLEMENT
            docker_socket_want.parent.mkdir(parents=True, exist_ok=True)
            docker_socket_want.symlink_to(services.DOCKER_SOCKET_TARGET)
            webdav_want = root / services.WEB_DAV_AUTOSTART
            webdav_want.parent.mkdir(parents=True, exist_ok=True)
            webdav_want.symlink_to(services.WEB_DAV_AUTOSTART_TARGET)
            nfs_want = root / "etc/systemd/system/multi-user.target.wants/nfs-server.service"
            nfs_want.parent.mkdir(parents=True, exist_ok=True)
            nfs_want.symlink_to("/lib/systemd/system/nfs-server.service")
            (root / "etc/exports").write_text("# no shares\n")
            state = root / "var/lib/nfs/state"
            state.parent.mkdir(parents=True, exist_ok=True)
            state.touch()
            for path, (command, _) in services.NATIVE_SERVICE_POLICY.items():
                unit = root / path
                unit.write_text(f"[Service]\nExecStart={command}\nEnvironmentFile=-/etc/nut/nut.conf\n")
                unit.chmod(0o755)
            (root / services.FILE_MONITOR_UNIT).write_text("[Service]\nExecStart=/usr/trim/bin/trim_file_monitor\n")
            for name, modules in services.DONOR_MODULE_REQUESTS.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("# donor\n" + "\n".join(modules) + "\n")
            zram = root / "etc/modules-load.d/20-zram-generator.conf"
            zram.write_text("zram\n")
            (root / "etc/modules-load.d/modules.conf").symlink_to("../modules")
            (root / "etc/passwd").write_text("Debian-exim:x:106:117::/var/spool/exim4:/usr/sbin/nologin\n")
            (root / "etc/group").write_text("adm:x:4:\n")
            (root / services.PAM_COMMON_SESSION).write_text(
                "session required pam_unix.so\nsession optional pam_systemd.so\n")
            (root / services.PAM_MKHOMEDIR_MODULE).touch()
            wsdd2 = root / services.WSD_DAEMON
            wsdd2.parent.mkdir(parents=True, exist_ok=True)
            wsdd2.touch(mode=0o755)
            (root / services.WSD_UNIT).write_text("[Service]\nExecStart=/usr/trim/bin/wsdd2 -4\n")
            pstore_link = root / native.PSTORE_LINK
            pstore_link.parent.mkdir()
            pstore_link.symlink_to("/lib/systemd/system/systemd-pstore.service")
            hook = root / "etc/kernel/postinst.d/10-sync-dtb"
            hook.touch(mode=0o755)
            (root / "root").chmod(0o777)
            (root / "lib").symlink_to("usr/lib", target_is_directory=True)
            (root / "etc/fstab").write_text("/dev/mmcblk0p2 / btrfs defaults 0 1\n"
                                          "/dev/mmcblk0p1 /boot ext4 defaults 0 2\n"
                                          "tmpfs /tmp tmpfs defaults,nosuid 0 0\n")
            (root / "etc/initramfs-tools/update-initramfs.conf").write_text("update_initramfs=yes\n")
            (root / "var/lib/dpkg/status").write_text(
                "Package: linux-image-old\nStatus: install ok installed\n\n"
                "Package: trim\nStatus: install ok installed\n")
            firmware = work / "firmware.tar"
            with tarfile.open(firmware, "w") as archive:
                for path in sorted(firmware_policy.REQUIRED_FIRMWARE | firmware_policy.QCA6390_FIRMWARE):
                    member = tarfile.TarInfo(path)
                    member.size = 3
                    archive.addfile(member, io.BytesIO(b"abc"))
            uuid = "00000000-0000-4000-8000-000000000000"
            for name in ("usr/bin/openssl", "usr/bin/python3", "usr/bin/findmnt", "usr/bin/btrfs", "usr/sbin/blockdev"):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
                path.chmod(0o755)
            userland_source = {"kind": "fnos-uefi-iso-trimfs", "version": "1.2.1011"}
            with patch.object(base, "install_bluez", return_value={}), \
                    patch.object(base, "install_regdb", return_value={}), \
                    patch.object(base, "install_wifi", return_value={}), \
                    patch.object(base, "install_raid_glibc") as glibc:
                record = base.prepare_base(root, firmware, native.digest(firmware, "sha256"),
                                           False, False, None, None, None)
                native.configure(root, userland_source, record, uuid)
            glibc.assert_called_once_with(root, None)
            for name in native.EARLY_API_MOUNTPOINTS:
                self.assertEqual((root / name).stat().st_mode & 0o777, 0o555)
            ota_tool = root / native.OTA_TOOL
            self.assertEqual(ota_tool.stat().st_mode & 0o777, 0o755)
            self.assertEqual(ota_tool.read_bytes(), (scripts / "umi-ota.py").read_bytes())
            self.assertEqual((root / "etc/fstab").read_text(), native.FSTAB.format(uuid=uuid))
            self.assertTrue((root / "usr/trim").is_dir())
            policy = json.loads((root / "etc/umi-build/rootfs-policy.json").read_text())
            self.assertEqual(policy["userland_source"], userland_source)
            self.assertEqual(hook.stat().st_mode & 0o111, 0)
            self.assertEqual((root / "root").stat().st_mode & 0o777, 0o700)
            self.assertFalse(list((root / "usr/lib/modules").iterdir()))
            self.assertFalse(list((root / "boot").iterdir()))
            self.assertTrue((root / "usr/src" / base.TRIAL_KERNEL_HEADERS / "include/generated").is_dir())
            self.assertFalse((root / "usr/src/linux-headers-old").exists())
            self.assertEqual((root / "etc/systemd/system/resize-rootfs.service").readlink(), Path("/dev/null"))
            self.assertEqual((root / "etc/systemd/system/docker.socket").readlink(), Path("/dev/null"))
            self.assertNotIn("docker.socket", (root / "etc/systemd/system/docker.service").read_text())
            self.assertIn("ConditionPathExists=!/etc/umi-build/rootfs-policy.json",
                          (root / native.DONOR_RESIZE_GUARD).read_text().splitlines())
            self.assertFalse((root / native.NATIVE_WANTS / native.USB_ACM_UNIT).is_symlink())
            self.assertTrue((root / native.USB_ACM_RULE).is_file())
            wifi_config = root / "etc/modprobe.d/80-umi-wifi.conf"
            self.assertIn("softdep ath11k_pci pre: qrtr", wifi_config.read_text().splitlines())
            self.assertEqual(wifi_config.stat().st_mode & 0o777, 0o644)
            fan_policy = root / "etc/systemd/system/pwm-fancontrol.service.d/90-umi-board-config.conf"
            self.assertEqual(fan_policy.read_text(), "[Unit]\nConditionPathExists=/boot/board.json\n")
            self.assertEqual(fan_policy.stat().st_mode & 0o777, 0o644)
            usb_unit = (root / "usr/lib/systemd/system/umi-usb-acm.service").read_text()
            self.assertIn("BindsTo=sys-class-udc-a600000.usb.device", usb_unit)
            self.assertIn("After=systemd-modules-load.service sys-kernel-config.mount "
                          "sys-class-udc-a600000.usb.device", usb_unit)
            usb_rule = (root / native.USB_ACM_RULE).read_text()
            self.assertIn('ENV{SYSTEMD_ALIAS}+="/sys/class/udc/a600000.usb"', usb_rule)
            self.assertIn('ENV{SYSTEMD_WANTS}+="umi-usb-acm.service"', usb_rule)
            self.assertEqual((root / native.NATIVE_WANTS / native.ROOT_GROW_UNIT).readlink(),
                             Path(f"/usr/lib/systemd/system/{native.ROOT_GROW_UNIT}"))
            self.assertEqual((root / native.USB_GETTY_MASK).readlink(), Path("/dev/null"))
            self.assertFalse(legacy_rule.exists())
            self.assertFalse(donor_getty_want.is_symlink())
            self.assertEqual((root / native.NATIVE_WANTS / native.RECORDER_UNIT).readlink(),
                             Path(f"/usr/lib/systemd/system/{native.RECORDER_UNIT}"))
            self.assertFalse(docker_socket_want.exists())
            self.assertFalse(docker_socket_want.is_symlink())
            self.assertFalse(webdav_want.exists())
            self.assertFalse(webdav_want.is_symlink())
            self.assertEqual((root / webdav_config.WEB_DAV_CONFIG).read_text(), webdav_config.WEB_DAV_DEFAULT)
            self.assertEqual((root / webdav_config.WEB_DAV_CONFIG).stat().st_mode & 0o777, 0o644)
            self.assertEqual((root / "etc/systemd/system" / services.DONOR_GETTY).readlink(), Path("/dev/null"))
            self.assertEqual((root / services.WSD_DROPIN).read_text(), services.WSD_CONFIG)
            for path, (command, dropin) in services.NATIVE_SERVICE_POLICY.items():
                unit = root / path
                self.assertIn(f"ExecStart={command}\n", unit.read_text())
                self.assertEqual(unit.stat().st_mode & 0o111, 0)
                self.assertEqual((root / services.service_dropin(path)).read_text(), dropin)
            webdav = (root / services.service_dropin("etc/systemd/system/webdav.service")).read_text()
            self.assertIn(f"Requires={rpc.WEB_DAV_RPC_READY_UNIT}\n", webdav)
            self.assertIn(f"After={rpc.WEB_DAV_RPC_READY_UNIT}\n", webdav)
            self.assertIn("ExecStartPre=/usr/local/libexec/umi-webdav-transports\n", webdav)
            ready = root / f"etc/systemd/system/{rpc.WEB_DAV_RPC_READY_UNIT}"
            self.assertEqual(ready.read_text(), rpc.WEB_DAV_RPC_READY_SERVICE)
            self.assertIn("Type=oneshot\nRemainAfterExit=yes\n", ready.read_text())
            self.assertIn("BindsTo=" + " ".join(rpc.WEB_DAV_RPC_UNITS) + "\n", ready.read_text())
            share = root / services.service_dropin("etc/systemd/system/share_service.service")
            self.assertIn(rpc.WEB_DAV_RPC_READY_UNIT, share.read_text())
            for socket in rpc.WEB_DAV_RPC_SOCKETS:
                self.assertIn(f"[ -S /run/trim_app_cgi/{socket} ]", ready.read_text())
            self.assertIn(f"done; sleep {rpc.WEB_DAV_RPC_STARTUP_GRACE_SECONDS}'\n", ready.read_text())
            pam_session = (root / services.PAM_COMMON_SESSION).read_text()
            self.assertIn(services.PAM_MKHOMEDIR_LINE, pam_session)
            self.assertLess(pam_session.index(services.PAM_MKHOMEDIR_LINE),
                            pam_session.index("pam_systemd.so"))
            tfa = root / services.service_dropin("etc/systemd/system/trim_tfa.service")
            self.assertEqual(tfa.read_text(), rpc.TRIM_TFA_RPC_STARTUP)
            stream = root / services.service_dropin("etc/systemd/system/dsmgr.service")
            self.assertIn("After=rpc_broker.service trim_main.service", stream.read_text())
            self.assertIn("[ -S /run/trim_app_cgi/rpcbroker ] && [ -S /run/trim_app_cgi/trim ]", stream.read_text())
            docker = root / services.service_dropin("etc/systemd/system/docker.service")
            self.assertIn("ExecCondition=/usr/trim/bin/dockermgr --prepare-docker-config\n", docker.read_text())
            self.assertIn("ExecStart=/usr/bin/dockerd --log-level=error --tls=false -H unix:///var/run/docker.sock --userland-proxy-path=/usr/bin/docker-proxy\n", docker.read_text())
            self.assertIn("RestartPreventExitStatus=203", docker.read_text())
            self.assertNotIn("wait_resolv_nameserver.sh", docker.read_text())
            ftp = root / services.service_dropin("etc/systemd/system/smbftpd.service")
            self.assertIn("[Service]\nType=forking\nPIDFile=/run/smbftpd.pid\n", ftp.read_text())
            self.assertFalse(nfs_want.is_symlink())
            self.assertFalse(state.exists())
            self.assertIn("Wants=dsmgr.service", docker.read_text())
            self.assertIn("ExecCondition=/usr/bin/test -S /run/docker.sock", stream.read_text())
            self.assertNotIn("ConditionPathIsSocket=", stream.read_text())
            self.assertIn("After=docker.service", stream.read_text())
            nfs_tracker = root / services.service_dropin("usr/lib/systemd/system/nfsdcld.service")
            self.assertIn("[Unit]\nPartOf=nfs-server.service\n", nfs_tracker.read_text())
            self.assertIn("LogRateLimitBurst=200\n", nfs_tracker.read_text())
            nfs_server = root / services.service_dropin("usr/lib/systemd/system/nfs-server.service")
            self.assertEqual(nfs_server.read_text(), "[Service]\nExecStop=\nExecStop=/usr/local/libexec/umi-nfs-stop\n")
            self.assertEqual((root / services.EXIM_TMPFILES).read_text(), services.EXIM_LOG_POLICY)
            self.assertEqual((root / services.FILE_MONITOR_DBUS).read_text(), services.FILE_MONITOR_POLICY)
            self.assertEqual(zram.read_text(), "zram\n")
            self.assertEqual((root / "etc/modules-load.d/modules.conf").readlink(), Path("../modules"))
            for name, modules in services.DONOR_MODULE_REQUESTS.items():
                self.assertEqual((root / name).read_text(), "# donor\n" + "".join(f"# Umi: {m}\n" for m in modules))
            self.assertIn("ExecStart=/usr/trim/bin/wsdd2 -4", (root / services.WSD_UNIT).read_text())
            self.assertFalse((root / "etc/systemd/system/serial-getty@.service").is_symlink())
            for name, mode in (native.CONSOLE_FILES | native.NATIVE_SUPPORT_FILES).items():
                self.assertEqual((root / name).stat().st_mode & 0o777, mode)
            self.assertEqual((root / "usr/local/sbin/umi-serial-console").stat().st_mode & 0o777, 0o755)
            self.assertEqual((root / "usr/local/sbin/umi-power").stat().st_mode & 0o777, 0o755)
            self.assertIn("Storage=persistent", (root / "etc/systemd/journald.conf.d/90-umi-boot-log.conf").read_text())
            self.assertEqual(pstore_link.readlink(), Path("/lib/systemd/system/systemd-pstore.service"))
            self.assertEqual((root / "etc/initramfs-tools/update-initramfs.conf").read_text(), "update_initramfs=no\n")
            self.assertTrue((root / "usr/lib/firmware/qcom/sm8250/a650_zap.mbn").is_file())
