#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Guard UFS PHY regulator ownership and probe failure cleanup in the patch."""
from pathlib import Path
import subprocess
import unittest


PATCH = Path(__file__).with_name("ufs-link.patch")


class UfsRegulatorPatchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = PATCH.read_text(encoding="utf-8")

    def test_reads_state_before_voltage_and_enable_request(self):
        text = self.text
        state = "+\t\twas_enabled = regulator_get_enable(supply);"
        voltage = "+\t\tret = regulator_set_value(supply, min_uv);"
        enable = "+\t\t\tret = regulator_set_enable(supply, true);"
        self.assertIn(state, text)
        self.assertIn("+\t\tif (was_enabled < 0)", text)
        self.assertLess(text.index(state), text.index(voltage))
        self.assertLess(text.index(voltage), text.index(enable))
        self.assertIn("+\t\tif (!was_enabled) {", text)

    def test_only_successful_new_vote_is_owned_and_logged_clearly(self):
        text = self.text
        self.assertIn("+\t\tint enabled_here = 0;", text)
        self.assertIn("+\t\t\tif (!ret) {", text)
        self.assertIn("+\t\t\t\tenabled[(*count)++] = supply;", text)
        self.assertIn("+\t\t\t\tenabled_here = 1;", text)
        self.assertIn(
            "+\t\tprintf(\"UFS PHY supply %s %s=%u was_enabled=%d acquired_vote=%d\\n\",",
            text,
        )
        self.assertNotIn("enable=%d", text)
        self.assertNotIn("+\t\tret = regulator_get_enable(supply);", text)

    def test_unwind_releases_owned_votes_in_reverse_and_ignores_ealready(self):
        text = self.text
        start = text.index("+static void qmp_ufs_vreg_unwind")
        end = text.index(" static int qmp_ufs_reset_init", start)
        unwind = text[start:end]
        self.assertIn("+\t\tstruct udevice *supply = enabled[--count];", unwind)
        self.assertIn("+\t\tint ret = regulator_set_enable(supply, false);", unwind)
        self.assertIn("+\t\tif (ret && ret != -EALREADY)", unwind)
        self.assertIn("+\t\t\tdev_warn(supply, \"failed to release PHY supply: %d\\n\", ret);", unwind)

    def test_partial_vreg_init_failures_share_the_probe_unwind(self):
        text = self.text
        start = text.index("+static int qmp_ufs_vreg_init")
        end = text.index(" static int qmp_ufs_reset_init", start)
        init = text[start:end]
        for failure in (
            "+\t\tif (ret)\n+\t\t\treturn ret;",
            "+\t\t    min_uv != max_uv)\n+\t\t\treturn -EINVAL;",
            "+\t\tif (was_enabled < 0)\n+\t\t\treturn was_enabled;",
            "+\t\tif (ret)\n+\t\t\treturn ret;",
            "+\t\t\tif (ret && ret != -EALREADY)\n+\t\t\t\treturn ret;",
        ):
            self.assertIn(failure, init)
        self.assertIn("+\tif (ret) {\n+\t\tdev_err(dev, \"failed to get UFS voltage regulators: %d\\n\", ret);\n+\t\tgoto err_vregs;", text)
        self.assertIn("+\tqmp_ufs_vreg_unwind(enabled, count);", text)

    def test_all_probe_errors_reach_regulator_unwind_after_clock_cleanup(self):
        text = self.text
        self.assertIn("+\tret = qmp_ufs_vreg_init(dev, qmp, enabled, &count);", text)
        self.assertIn("+\t\tgoto err_vregs;", text)
        self.assertIn("+err_clks:", text)
        self.assertIn("+err_vregs:", text)
        self.assertLess(text.index("+err_clks:"), text.index("+\tqmp_ufs_vreg_unwind(enabled, count);"))
        self.assertLess(text.index("+\t\tdev_warn(dev, \"failed to release PHY clocks\\n\");"),
                        text.index("+\tqmp_ufs_vreg_unwind(enabled, count);"))

    def test_patch_has_valid_unified_diff_structure(self):
        result = subprocess.run(["git", "apply", "--numstat"], input=PATCH.read_bytes(),
                                capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))


if __name__ == "__main__":
    unittest.main()
