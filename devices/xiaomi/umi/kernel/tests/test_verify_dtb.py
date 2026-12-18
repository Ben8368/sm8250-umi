"""Exercise the CSOT verifier on real FDT cells without a kernel build or hardware."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


VERIFY = Path(__file__).resolve().parents[1] / "scripts/verify-dtb.py"
DTS = """/dts-v1/;
/ {
    model = "Xiaomi Mi 10 (CSOT)";
    tlmm: pins { gpio-controller; #gpio-cells = <2>; gpio-reserved-ranges = <28 4> GPIO50_RESERVATION; };
    other: other-pins { gpio-controller; #gpio-cells = <2>; };
    pm8150b_typec: typec { connector { power-role = "sink"; data-role = "device";
        capabilities { caps-1 { sink-pdos = <0x2d000 0xc0000000>; }; }; }; };
    umi_charger: charger { compatible = "qcom,pm8150b-charger"; };
    umi_fg: fg { compatible = "qcom,pm8150b-fg"; };
    i2c15: i2c { umi_pps: charger@66 { compatible = "xiaomi,umi-bq25970"; reg = <0x66>;
        interrupt-parent = <&tlmm>; interrupts = <PUMP_IRQ 2>;
        power-supplies = <&pm8150b_typec>; xiaomi,switch-charger = <&umi_charger>;
        xiaomi,fuel-gauge = <&umi_fg>; }; };
    umi_nfc: nfc { compatible = "nxp,sn100t"; reg = <0x28>; };
    chosen { framebuffer: framebuffer@9c000000 { compatible = "simple-framebuffer"; status = "FB_STATUS";
        reg = <0 0x9c000000 0 0x2300000>; width = <1080>; height = <2340>;
        stride = <FB_STRIDE>; format = "a8r8g8b8"; }; };
    reserved-memory { dfps-data@9e300000 { reg = <0 0x9e300000 0 0x100000>; }; cont_splash_mem: splash { reg = <0 0x9c000000 0 0x2300000>; no-map; }; };
    dispcc: clock-controller { #reset-cells = <1>; };
    vreg_l9a_1p2: ldo9 {};
    vreg_l5a_0p88: ldo5 {};
    mdss: display {
        status = "okay"; resets = <&dispcc 0>;
        mdss_dsi0_phy: phy { status = "okay"; vdds-supply = <&vreg_l5a_0p88>; };
        mdss_dsi0: dsi {
            status = "okay"; vdda-supply = <&vreg_l9a_1p2>; LEGACY_SUPPLY
            port { mdss_dsi0_out: endpoint { remote-endpoint = <&umi_csot_in>; data-lanes = <0 1 2 3>; }; };
            umi_csot: panel@0 {
                reset-gpios = <&tlmm 12 1>; compatible = "xiaomi,umi-csot"; RATE_GPIO
                port { umi_csot_in: endpoint { remote-endpoint = <&mdss_dsi0_out>; }; };
            };
        };
    };
};"""


RX_TREE = """
/ {
    pm8150b_gpios: pmic-gpios { gpio-controller; #gpio-cells = <2>;
        rx_pump_off: pump-off { output-low; };
        other_state: other-state {};
    };
    i2c16: wireless-i2c { status = "okay";
        umi_wireless_rx: charger@61 { compatible = "xiaomi,umi-rx1619"; reg = <0x61>;
            interrupts-extended = <&tlmm 157 3>; enable-gpios = <&tlmm 155 1>;
            power-good-gpios = <&pm8150b_gpios 7 0>;
        };
        umi_divider: voltage-divider@55 { compatible = "xiaomi,umi-ln8282"; reg = <0x55>;
            power-supplies = <&umi_wireless_rx>;
        };
    };
};
&umi_charger {
    qcom,wireless-rx = <&umi_wireless_rx>;
    qcom,wireless-divider = <&umi_divider>;
    qcom,wireless-pump-monitor = <&umi_pps>;
    wireless-q1-gpios = <&tlmm 82 0>;
    wireless-switch-gpios = <&tlmm 152 0>;
    wireless-pass-gpios = <&tlmm 153 0>;
    wireless-hw-sleep-gpios = <&tlmm 78 0>;
    wireless-pump-gpios = <&pm8150b_gpios 1 0>;
    pinctrl-0 = <&rx_pump_off>;
};
"""


class WirelessDtbTests(unittest.TestCase):
    def verify_rx(self, tree, rx):
        base = (DTS.replace("RATE_GPIO", "disprate-gpios = <&tlmm 50 0>;")
                .replace("FB_STATUS", "okay").replace("FB_STRIDE", "4320")
                .replace("LEGACY_SUPPLY", "").replace("PUMP_IRQ", "68")
                .replace("GPIO50_RESERVATION", ""))
        with tempfile.TemporaryDirectory() as tmp:
            dtb = Path(tmp) / "fixture.dtb"
            subprocess.run(["dtc", "-q", "-@", "-o", dtb], input=base + tree, text=True, check=True)
            return subprocess.run([sys.executable, VERIFY, dtb, "90", "1", rx], capture_output=True, text=True)

    def test_active_profiles_use_verified_wiring(self):
        for rx in ("observe", "link", "epp", "buck"):
            with self.subTest(rx=rx):
                result = self.verify_rx(RX_TREE, rx)
                self.assertEqual(result.returncode, 0, result.stderr)
        result = self.verify_rx(RX_TREE, "off")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("wireless RX disabled profile", result.stderr)

    def test_rejects_incorrect_wireless_wiring(self):
        cases = (("i2c16: wireless-i2c { status = \"okay\";",
                  "i2c16: wireless-i2c { status = \"disabled\";", "wireless I2C bus"),
                 ("&tlmm 155 1", "&tlmm 155 0", "RX1619 wiring"),
                 ("power-supplies = <&umi_wireless_rx>", "power-supplies = <&umi_pps>", "LN8282 node"),
                 ("wireless-pump-monitor = <&umi_pps>", "wireless-pump-monitor = <&umi_fg>", "qcom,wireless-pump-monitor"),
                 ("<&tlmm 152 0>", "<&tlmm 152 1>", "wireless switch GPIO"),
                 ("pinctrl-0 = <&rx_pump_off>", "pinctrl-0 = <&other_state>", "wireless pump defaults off"),
                 ("output-low;", "output-high;", "wireless pump defaults off"))
        for good, bad, reason in cases:
            with self.subTest(reason=reason, bad=bad):
                self.assertIn(good, RX_TREE)
                result = self.verify_rx(RX_TREE.replace(good, bad), "buck")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Unexpected compiled CSOT DTB: " + reason, result.stderr)


class RateGpioTests(unittest.TestCase):
    def test_rate_gpio(self):
        cases = [("60", "", False), ("90", "", False), ("60", "&tlmm 50 0", False),
                 ("90", "&tlmm 50 0", True), ("90", "&other 50 0", False),
                 ("90", "&tlmm 51 0", False), ("90", "&tlmm 50 1", False)]
        with tempfile.TemporaryDirectory() as tmp:
            dtb = Path(tmp) / "fixture.dtb"
            scenarios = [(r, c, 'okay', '4320', '', valid) for r, c, valid in cases]
            scenarios.extend([('60', '', 'disabled', '4320', '', False),
                              ('90', '&tlmm 50 0', 'disabled', '4320', '', False),
                              ('90', '&tlmm 50 0', 'okay', '4352', '', False),
                              ('90', '&tlmm 50 0', 'okay', '4320', 'refgen-supply = <&vreg_l9a_1p2>;', False)])
            for rate, cells, status, stride, supply, valid, pump_irq in (
                    [(*case, '68') for case in scenarios]
                    + [('90', '&tlmm 50 0', 'okay', '4320', '', False, '69')]):
                with self.subTest(rate=rate, cells=cells, status=status):
                    prop = f"disprate-gpios = <{cells}>;" if cells else ""
                    dts = (DTS.replace("RATE_GPIO", prop).replace("FB_STATUS", status)
                           .replace("FB_STRIDE", stride).replace("LEGACY_SUPPLY", supply)
                           .replace("PUMP_IRQ", pump_irq).replace("GPIO50_RESERVATION", ", <50 1>" if rate == "60" else ""))
                    subprocess.run(["dtc", "-q", "-@", "-o", dtb],
                                   input=dts, text=True, check=True)
                    result = subprocess.run([sys.executable, VERIFY, dtb, rate], capture_output=True)
                    self.assertEqual(result.returncode == 0, valid, result.stderr)
                    if not valid:
                        self.assertIn(b"Unexpected compiled CSOT DTB: ", result.stderr)
