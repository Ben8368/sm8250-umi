# SPDX-License-Identifier: GPL-2.0-only
"""Host regressions for pre-enrollment USB diagnostics (no USB devices needed)."""
import importlib.util
import io
from pathlib import Path
import os
import select
import subprocess
import tempfile
import tty
from types import SimpleNamespace
import unittest

scripts = Path(__file__).resolve().parents[1]
overlay = scripts.parents[2] / "devices/xiaomi/umi/rootfs-overlay"
spec = importlib.util.spec_from_file_location("capture_usb_console", scripts.parents[2] / "tools/device/capture-usb-console.py")
capture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(capture)


class NativeUsbTests(unittest.TestCase):
    def test_network_services_wait_for_their_runtime_prerequisites(self):
        usb_unit = (overlay / "usr/lib/systemd/system/umi-usb-network.service").read_text()
        self.assertIn("Wants=NetworkManager.service ovs-vswitchd.service", usb_unit)
        self.assertIn("After=umi-usb-acm.service NetworkManager.service ovs-vswitchd.service", usb_unit)
        avahi_dropin = (overlay / "etc/systemd/system/avahi-daemon.service.d/90-umi-compat.conf").read_text()
        self.assertIn("Wants=NetworkManager.service", avahi_dropin)
        self.assertIn("After=NetworkManager.service", avahi_dropin)

    def test_ncm_template_requires_umi_controller(self):
        script = (overlay / "usr/local/sbin/umi-usb-network").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "controller/gadget").mkdir(parents=True)
            (root / "other/gadget").mkdir(parents=True)
            (root / "host_addr").write_bytes(b"02:00:00:00:00:01\n")
            script = script.replace("/sys/kernel/config/usb_gadget/umi-acm/functions/ncm.usb0", tmp)
            script = script.replace("/sys/class/net/umiusb0", tmp)
            script = script.replace("/sys/class/udc/a600000.usb/device", str(root / "controller"))
            script = script.replace("exec /usr/sbin/dnsmasq", "echo dnsmasq")
            nmcli = r'''
                nmcli() {
                    if [[ "$*" == "-g GENERAL.STATE dev show umiusb0-ovs" ]]; then
                        echo "100 (connected)"
                    else
                        echo setup
                    fi
                }
            '''
            for name, controller, expected in (
                    ("umiusb%d", "controller", True), ("umiusb%d", "other", False),
                    ("umiusb%d", None, False), ("umiusb1", "controller", False),
                    ("usb%d", "controller", False)):
                with self.subTest(name=name, controller=controller):
                    (root / "ifname").write_text(name + "\n")
                    device = root / "device"
                    device.unlink(missing_ok=True)
                    if controller:
                        device.symlink_to(root / controller / "gadget", target_is_directory=True)
                    run = subprocess.run(["bash", "-c", "ip() { return 0; }\n" + nmcli + script],
                                         capture_output=True, text=True)
                    self.assertEqual(run.returncode == 0, expected, run.stderr)
                    self.assertEqual("--dhcp-host=02:00:00:00:00:01,172.16.42.2" in run.stdout, expected)

    def test_setup_activation_respects_ovs_and_vendor_profiles(self):
        script = (overlay / "usr/local/sbin/umi-usb-network").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ifname").write_text("umiusb0\n")
            (root / "host_addr").write_bytes(b"02:00:00:00:00:01\n\0")
            script = script.replace("/sys/kernel/config/usb_gadget/umi-acm/functions/ncm.usb0", tmp)
            script = script.replace("/sys/class/net/umiusb0", tmp)
            script = script.replace("exec /usr/sbin/dnsmasq", "echo dnsmasq")
            mock = r'''
                ip() {
                    if [[ $ovs == yes ]]; then
                        [[ "$*" == "link show dev umiusb0-ovs" ]]
                    else
                        [[ "$*" == "link show dev umiusb0" ]]
                    fi
                }
                nmcli() {
                    case "$1 $2" in
                        "-g GENERAL.CONNECTION") echo "$current" ;;
                        "-g GENERAL.STATE")
                            if [[ "$5" == "umiusb0-ovs" && $ovs == yes ]]; then
                                echo "100 (connected)"
                            elif [[ "$5" == "umiusb0" && $physical == yes ]]; then
                                echo "100 (connected)"
                            else
                                echo "20 (unavailable)"
                            fi ;;
                        "-g ipv4.method") echo "$method" ;;
                        "--wait 15")
                            echo activated
                            ovs=$appears
                            [[ $status != 0 ]] || physical=yes
                            return "$status" ;;
                        *) return 99 ;;
                    esac
                }
                ovs=$1 current=$2 method=$3 appears=$4 status=$5 physical=no
                [[ $current == -- ]] || physical=yes
                sleep() { :; }
            '''
            for args, activate, success in (
                    (("no", "--", "manual", "no", "0"), True, True),
                    (("yes", "--", "manual", "no", "0"), False, True),
                    (("no", "vendor", "manual", "no", "0"), False, True),
                    (("no", "--", "auto", "no", "0"), False, False),
                    (("no", "--", "manual", "yes", "3"), True, True),
                    (("no", "--", "manual", "no", "3"), True, False)):
                with self.subTest(args=args):
                    run = subprocess.run(["bash", "-c", mock + script, "test", *args],
                                         capture_output=True, text=True)
                    self.assertEqual(run.stderr, "")
                    self.assertEqual(run.returncode == 0, success)
                    self.assertEqual("activated" in run.stdout, activate)
                    self.assertEqual("--dhcp-host=02:00:00:00:00:01,172.16.42.2" in run.stdout, success)

    def test_dnsmasq_waits_for_ovs_and_binds_only_to_the_active_interface(self):
        script = (overlay / "usr/local/sbin/umi-usb-network").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ifname").write_text("umiusb0\n")
            (root / "host_addr").write_bytes(b"02:00:00:00:00:01\n")
            counter_file = root / "ovs-state-count"
            counter_file.write_text("0")
            script = script.replace("/sys/kernel/config/usb_gadget/umi-acm/functions/ncm.usb0", tmp)
            script = script.replace("/sys/class/net/umiusb0", tmp)
            script = script.replace(
                "exec /usr/sbin/dnsmasq", 'echo "dnsmasq interface=$dhcp_interface"')
            mock = r'''
                state_count_file=__STATE_COUNT_FILE__
                ip() {
                    if [[ "$*" == "link show dev umiusb0-ovs" ]]; then return 1; fi
                    return 1
                }
                nmcli() {
                    case "$1 $2" in
                        "-g GENERAL.CONNECTION") echo -- ;;
                        "-g GENERAL.STATE")
                            polls=$(< "$state_count_file")
                            polls=$((polls + 1))
                            printf '%s' "$polls" > "$state_count_file"
                            if [[ "$5" == "umiusb0-ovs" && $polls -ge 3 ]]; then
                                echo "100 (connected)"
                            else
                                echo "20 (unavailable)"
                            fi ;;
                        "-g ipv4.method") echo manual ;;
                        "--wait 15") echo activated ;;
                        *) return 99 ;;
                    esac
                }
                sleep() { :; }
            '''
            mock = mock.replace("__STATE_COUNT_FILE__", str(counter_file))
            run = subprocess.run(["bash", "-c", mock + script], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("dnsmasq interface=umiusb0-ovs", run.stdout)

    def test_dnsmasq_only_names_interfaces_that_exist_at_startup(self):
        script = (overlay / "usr/local/sbin/umi-usb-network").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ifname").write_text("umiusb0\n")
            (root / "host_addr").write_text("02:00:00:00:00:01\n")
            script = script.replace("/sys/kernel/config/usb_gadget/umi-acm/functions/ncm.usb0", tmp)
            script = script.replace("/sys/class/net/umiusb0", tmp)
            script = script.replace(
                "exec /usr/sbin/dnsmasq", 'printf "interface=%s\\n" "$dhcp_interface"')
            mock = r'''
                ip() { [[ "$*" == "link show dev umiusb0-ovs" ]] && return 1; return 1; }
                nmcli() {
                    case "$1 $2" in
                        "-g GENERAL.CONNECTION") echo -- ;;
                        "-g GENERAL.STATE")
                            if [[ "$5" == "umiusb0-ovs" ]]; then echo "100 (connected)";
                            else echo "20 (unavailable)"; fi ;;
                        "-g ipv4.method") echo manual ;;
                        "--wait 15") echo activated ;;
                        *) return 99 ;;
                    esac
                }
                sleep() { :; }
            '''
            run = subprocess.run(["bash", "-c", mock + script], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("interface=umiusb0-ovs", run.stdout)

    def test_dnsmasq_uses_physical_interface_when_ovs_is_not_ready(self):
        script = (overlay / "usr/local/sbin/umi-usb-network").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ifname").write_text("umiusb0\n")
            (root / "host_addr").write_text("02:00:00:00:00:01\n")
            script = script.replace("/sys/kernel/config/usb_gadget/umi-acm/functions/ncm.usb0", tmp)
            script = script.replace("/sys/class/net/umiusb0", tmp)
            script = script.replace("exec /usr/sbin/dnsmasq", 'echo "interface=$dhcp_interface"')
            mock = r'''
                ip() {
                    [[ "$*" == "link show dev umiusb0" ]]
                }
                nmcli() {
                    case "$1 $2" in
                        "-g GENERAL.CONNECTION") echo vendor ;;
                        "-g GENERAL.STATE")
                            if [[ "$5" == "umiusb0" ]]; then echo "100 (connected)";
                            else echo "20 (unavailable)"; fi ;;
                        *) return 99 ;;
                    esac
                }
                sleep() { :; }
            '''
            run = subprocess.run(["bash", "-c", mock + script], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("interface=umiusb0", run.stdout)

    def test_dnsmasq_rejects_nm_connected_physical_device_that_is_absent(self):
        script = (overlay / "usr/local/sbin/umi-usb-network").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ifname").write_text("umiusb0\n")
            (root / "host_addr").write_text("02:00:00:00:00:01\n")
            script = script.replace("/sys/kernel/config/usb_gadget/umi-acm/functions/ncm.usb0", tmp)
            script = script.replace("/sys/class/net/umiusb0", tmp)
            script = script.replace("exec /usr/sbin/dnsmasq", 'echo "interface=$dhcp_interface"')
            mock = r'''
                ip() { return 1; }
                nmcli() {
                    case "$1 $2" in
                        "-g GENERAL.CONNECTION") echo vendor ;;
                        "-g GENERAL.STATE")
                            if [[ "$5" == "umiusb0" ]]; then echo "100 (connected)";
                            else echo "20 (unavailable)"; fi ;;
                        *) return 99 ;;
                    esac
                }
                sleep() { :; }
            '''
            run = subprocess.run(["bash", "-c", mock + script], capture_output=True, text=True)
            self.assertEqual(run.returncode, 1)
            self.assertNotIn("interface=", run.stdout)

    def test_networkmanager_dispatcher_restarts_only_after_usb_interface_up(self):
        script = (overlay / "etc/NetworkManager/dispatcher.d/90-umi-usb-network").read_text()
        script = script.replace("/usr/bin/systemctl", "systemctl")
        script = script.replace(">/dev/null 2>&1 || :", "|| :")
        mock = r'''
            systemctl() { printf '%s\n' "$*"; }
            ''' + script
        for interface, action, expected in (
                ("umiusb0", "up", True), ("umiusb0-ovs", "up", True),
                ("wlp1s0", "up", False), ("umiusb0", "down", False)):
            with self.subTest(interface=interface, action=action):
                run = subprocess.run(["sh", "-c", mock, "test", interface, action],
                                     capture_output=True, text=True)
                self.assertEqual(run.returncode, 0)
                self.assertEqual("--no-block restart umi-usb-network.service" in run.stdout, expected)

    def test_dtbo_size_uses_blockdev_compatible_arguments(self):
        script = (overlay / "usr/local/sbin/umi-usb-bootlog").read_text()
        self.assertIn('blockdev --getsize64 "$part"', script)
        self.assertNotIn("blockdev --getsize64 --", script)

    def test_new_console_never_accepts_input(self):
        for pid in (0x0103, 0x0104):
            with self.subTest(pid=pid):
                port = SimpleNamespace(vid=0x1D6B, pid=pid, serial_number="UMI-LOG", device="COM9")
                self.assertEqual(capture.classify_port(port), ("COM9", False))
        port.serial_number = "UMI-RAM-PROBE"
        self.assertEqual(capture.classify_port(port), ("COM9", False))
        port.serial_number = "UMI-JOURNAL"
        self.assertEqual(capture.classify_port(port), ("COM9", False))
        port.serial_number = "UMI-ACM"
        self.assertEqual(capture.classify_port(port), ("COM9", True))
        port.serial_number = None
        self.assertIsNone(capture.classify_port(port))

    def test_bootlog_snapshot_only_emits_allowlisted_fields(self):
        result = subprocess.run(["bash", "-c", r'''
            source "$1"
            uname() { echo 6.18.65-csot-sm8250; }
            findmnt() { echo btrfs; }
            ip() { echo "12: umiusb0 inet 172.16.42.1/24 scope global umiusb0"; }
            systemctl() { echo "private-state"; }
            journalctl() { printf "usb test-token-1\nbtrfs test-token-2\nDSI test-token-3\n"; }
            timeout() { shift; "$@"; }
            boot_fields=$(safe_boot_fields <<< "androidboot.serialno=private-id androidboot.dtbo_idx=11 androidboot.oled_panel_id=0B")
            dtbo=
            snapshot
            safe_boot_fields <<< "androidboot.dtbo_idx=1234 androidboot.oled_panel_id=private-id"
        ''', "bootlog-test", str(overlay / "usr/local/sbin/umi-usb-bootlog")],
            check=True, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.stdout.splitlines(), [
            "UMI_BOOTLOG/1 BEGIN", "kernel=6.18.65-csot-sm8250", "rootfs=btrfs",
            "dtbo_index=11", "panel_id=0B", "dtbo_sha256=unavailable", "setup_ipv4=172.16.42.1/24",
            "umi-usb-acm.service=unavailable", "umi-usb-network.service=unavailable",
            "trim_init.service=unavailable", "trim_nginx.service=unavailable", "usersrv.service=unavailable",
            "recent_kernel_warnings=3 usb=1 storage=1 display=1", "UMI_BOOTLOG/1 END",
            "dtbo_index=unavailable", "panel_id=unavailable",
        ])

    def test_split_journal_across_serial_chunks_and_reconnect(self):
        kernel, system = io.BytesIO(), io.BytesIO()
        split = capture.JournalSplit(kernel, system)
        split.feed(b"UMI_BOOTLOG/1 BEGIN\r\nkernel=summary\nUMI_JOUR")
        split.feed(b"NAL/1 ALL BEGIN\r\n[    0.000000] umi ker")
        split.feed(b"nel: Starting\n                       detail\n[   10.100000] umi sshd[13]: Ready\n")
        split.feed(b"-- Boot abc --\n[   10.200000] umi kernel: too long")
        split.feed(b"x" * capture.MAX_SPLIT_LINE + b"\n[   10.30")
        split.reset()
        split.feed(b"0000] umi kernel: discarded\nUMI_JOURNAL/1 BEGIN\r\n"
                   b"[    0.000001] umi kernel: Reconnected\n")
        self.assertEqual(kernel.getvalue().splitlines(), [
            b"UMI_JOURNAL/1 ALL BEGIN", b"[    0.000000] umi kernel: Starting",
            b"                       detail", b"-- Boot abc --", b"UMI_JOURNAL/1 BEGIN",
            b"[    0.000001] umi kernel: Reconnected",
        ])
        self.assertEqual(system.getvalue().splitlines(), [
            b"UMI_JOURNAL/1 ALL BEGIN", b"[   10.100000] umi sshd[13]: Ready", b"-- Boot abc --",
            b"UMI_JOURNAL/1 BEGIN",
        ])

    def test_debug_reader_replays_only_on_fixed_request(self):
        master, slave = os.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        tty.setraw(slave)
        with tempfile.TemporaryDirectory() as temp:
            journal = Path(temp) / "journalctl"
            journal.write_text('#!/bin/sh\nprintf "%s\\n" "$*"\nexec sleep 30\n')
            journal.chmod(0o755)
            with subprocess.Popen(["bash", "-c", 'source "$1"; debug_console "$2"',
                                   "test", str(overlay / "usr/local/sbin/umi-usb-bootlog"),
                                   os.ttyname(slave)], env=dict(os.environ, PATH=temp+":"+os.environ["PATH"]),
                                  start_new_session=True) as reader:
                try:
                    os.write(master, b"x")
                    self.assertFalse(select.select([master], [], [], 0.2)[0])
                    for request, boot, marker in ((b"J", b"0", b"BEGIN"), (b"A", b"all", b"ALL BEGIN"),
                                                  (b"J", b"0", b"BEGIN")):
                        os.write(master, request)
                        frame = b""
                        while b"--follow" not in frame:
                            self.assertTrue(select.select([master], [], [], 3)[0], repr(frame))
                            frame += os.read(master, 1024)
                        self.assertIn(b"UMI_JOURNAL/1 " + marker, frame)
                        self.assertIn(b"--boot=" + boot, frame)
                        self.assertIn(b"--lines=all", frame)
                finally:
                    os.killpg(reader.pid, 15)
