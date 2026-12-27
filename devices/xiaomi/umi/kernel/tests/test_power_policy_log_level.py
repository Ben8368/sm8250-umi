"""Keep one-second charging telemetry out of persistent info-level logs."""
from pathlib import Path
import unittest


REPOSITORY = Path(__file__).resolve().parents[5]
POLICY = (REPOSITORY / "platforms/qualcomm/sm8250/sources/display-90/kernel/power/"
          "qcom_pm8150b_policy.c")


class PowerPolicyLogTests(unittest.TestCase):
    def test_periodic_charge_telemetry_uses_debug_level(self):
        source = POLICY.read_text(encoding="utf-8")
        line = next(line for line in source.splitlines() if '"umi-charge enabled=' in line)
        self.assertIn("dev_dbg(chip->dev", line)
        self.assertNotIn("dev_info(chip->dev", line)


if __name__ == "__main__":
    unittest.main()
