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
import native_rootfs_rpc as rpc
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
