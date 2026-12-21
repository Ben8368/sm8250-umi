"""Check the fixed address in the native CSOT hardware overlay."""
from pathlib import Path
import re
import unittest


class BluetoothAddressTests(unittest.TestCase):
    def test_native_overlay_has_fixed_controller_address(self):
        overlay = (Path(__file__).resolve().parents[1] /
                   'profiles/csot/release-hardware.dtsi').read_text(encoding='utf-8')
        node = re.search(r'&\{/soc@0/geniqup@9c0000/serial@998000/bluetooth\}\s*\{(.*?)^\};',
                         overlay, re.M | re.S)
        self.assertIsNotNone(node)
        addresses = re.findall(r'local-bd-address\s*=\s*\[([0-9a-fA-F\s]+)\];', node.group(1))
        self.assertEqual(len(addresses), 1)
        self.assertEqual(bytes.fromhex(addresses[0])[::-1].hex(':'), '48:87:59:fb:e1:ad')
