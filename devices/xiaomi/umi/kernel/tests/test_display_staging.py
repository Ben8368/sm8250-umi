# SPDX-License-Identifier: GPL-2.0-only
"""Check the board patch against the shared CSOT panel source."""
from pathlib import Path
import subprocess
import tempfile
import unittest


KERNEL = Path(__file__).resolve().parents[1]
PANEL = 'panel-xiaomi-umi-csot.c'
PANEL_SOURCE = KERNEL.parents[3] / 'platforms/qualcomm/sm8250/sources/display-90/kernel/display' / PANEL
OLD = b'mipi_dsi_dcs_set_display_brightness(c->dsi, backlight_get_brightness(bl))'
NEW = b'mipi_dsi_dcs_set_display_brightness_large(c->dsi, backlight_get_brightness(bl))'


class DisplayStaging(unittest.TestCase):
    def setUp(self):
        self.linux = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        subprocess.run(['git', 'init', '-q', self.linux], check=True)
        self.panel = self.linux / 'drivers/gpu/drm/panel' / PANEL
        self.panel.parent.mkdir(parents=True)

    def apply(self):
        return subprocess.run(['git', '-c', 'core.autocrlf=false', '-C', self.linux, 'apply',
                               '--whitespace=error', '--', KERNEL / 'drivers/display/csot/csot-panel-brightness.patch'], capture_output=True)

    def test_patch_replaces_only_the_brightness_call(self):
        original = PANEL_SOURCE.read_bytes()
        self.assertEqual(original.count(OLD), 1)
        self.panel.write_bytes(original)
        result = self.apply()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.panel.read_bytes(), original.replace(OLD, NEW))

    def test_drifted_brightness_call_stops_without_rewriting_panel(self):
        original = PANEL_SOURCE.read_bytes()
        drifted = original.replace(OLD, OLD.replace(b'c->dsi', b'dsi'))
        self.assertNotEqual(original, drifted)
        self.panel.write_bytes(drifted)
        self.assertNotEqual(self.apply().returncode, 0)
        self.assertEqual(self.panel.read_bytes(), drifted)
