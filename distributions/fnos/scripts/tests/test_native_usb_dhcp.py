# SPDX-License-Identifier: GPL-2.0-only
"""Verify DHCP service selection across physical and OVS network paths."""
from pathlib import Path
import subprocess
import tempfile
import unittest

scripts = Path(__file__).resolve().parents[1]
overlay = scripts.parents[2] / "devices/xiaomi/umi/rootfs-overlay"


class DhcpPolicyTests(unittest.TestCase):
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
