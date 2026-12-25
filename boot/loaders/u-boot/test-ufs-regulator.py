#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Guard UFS regulator ownership tracking in the downstream patch."""
from pathlib import Path
import subprocess
import unittest


PATCH = Path(__file__).with_name("ufs-link.patch")


class UfsRegulatorPatchTest(unittest.TestCase):
    def test_tracks_previous_enable_state_before_setting_voltage(self):
        text = PATCH.read_text(encoding="utf-8")
        state = "+\t\twas_enabled = regulator_get_enable(supply);"
        self.assertIn(state, text)
        self.assertIn("+\t\tif (was_enabled < 0)", text)
        self.assertIn("+\t\tif (!was_enabled) {", text)
        self.assertLess(text.index(state), text.index("+\t\tret = regulator_set_value(supply, min_uv);"))
        self.assertLess(text.index("+\t\tret = regulator_set_value(supply, min_uv);"),
                        text.index("+\t\tif (!was_enabled) {"))

    def test_does_not_use_overwritten_return_value_for_ownership(self):
        text = PATCH.read_text(encoding="utf-8")
        self.assertNotIn("+\t\tret = regulator_get_enable(supply);", text)
        self.assertNotIn("+\t\tif (!ret) {\n+\t\t\tret = regulator_set_enable(supply, true);", text)
        self.assertIn("+				enabled[(*count)++] = supply;", text)

    def test_patch_has_valid_unified_diff_structure(self):
        result = subprocess.run(["git", "apply", "--numstat"], input=PATCH.read_bytes(),
                                capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))


if __name__ == "__main__":
    unittest.main()
