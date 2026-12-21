"""Run real CSOT charging sub-stagers against isolated, copied inputs."""
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest


KERNEL = Path(__file__).resolve().parents[1]
ROOT = KERNEL.parents[3]
LAB = ROOT / 'platforms/qualcomm/sm8250/sources/display-90'
POWER = LAB / 'kernel/power'


@unittest.skipUnless(sys.platform.startswith('linux') and shutil.which('cc') and shutil.which('patch'),
                     'Linux host compiler and patch utility required')
class ChargingStagingTests(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        subprocess.run(['git', 'init', '-q', self.work], check=True)

    def test_host_gate_applies_fixture_inside_git_worktree(self):
        inputs = self.work / 'lab-build/source-inputs'
        for name in ('kernel', 'tests', 'tools'):
            shutil.copytree(LAB / name, inputs / name)
        fixture = inputs / 'tests/test_charge_policy.py'
        before = fixture.read_bytes()
        with self.subTest('nested working directory'):
            runpy.run_path(str(KERNEL / 'drivers/power/wired/05-stability.py'),
                           init_globals=dict(here=KERNEL, inputs=inputs))
            runpy.run_path(str(KERNEL / 'drivers/power/wired/30-watchdog.py'),
                           init_globals=dict(here=KERNEL, inputs=inputs, sys=sys))
            self.assertNotEqual(before, fixture.read_bytes())
            subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover',
                            '-s', 'tests', '-p', 'test_pps.py'], cwd=inputs, check=True)
        self.assertEqual(before, (LAB / 'tests/test_charge_policy.py').read_bytes())

    def test_staged_pd_receive_and_signal_tx_completion(self):
        receive = (POWER / 'pmic_pdphy_receive.inc').read_text(encoding='utf-8')
        phy = self.work / 'pdphy.c'
        isr = """static irqreturn_t qcom_pmic_typec_pdphy_isr(int irq, void *data)
{
    switch (irq) {
    case PMIC_PDPHY_SIG_TX_IRQ:
        tcpm_pd_transmit_complete(port, TCPC_TX_SUCCESS);
        break;
    case PMIC_PDPHY_SIG_RX_IRQ:
        queue_work(system_highpri_wq, &pmic_typec_pdphy->reset_work);
        break;
    }
}
"""
        check = runpy.run_path(str(KERNEL / 'drivers/power/charging-staged-check.py'))['check_pd']
        phy.write_text(receive + '\n' + isr, encoding='utf-8')
        check(phy, LAB)
        phy.write_text(receive + '\n' + isr.replace('TCPC_TX_SUCCESS', 'TCPC_TX_FAILED'), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'missing signal TX completion'):
            check(phy, LAB)
        phy.write_text(receive + '\n' + isr.replace('system_highpri_wq', 'system_wq'), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'missing prioritized hard reset'):
            check(phy, LAB)

    def test_final_wireless_sources_and_fault_paths(self):
        check = runpy.run_path(str(KERNEL / 'drivers/power/charging-staged-check.py'))['check_rx']
        for profile in ('off', 'observe', 'link', 'epp', 'buck'):
            with self.subTest(profile=profile):
                linux = self.work / profile
                supply = linux / 'drivers/power/supply/umi-wired'
                supply.mkdir(parents=True)
                subprocess.run(['git', 'init', '-q', linux], check=True)
                board = linux / 'arch/arm64/boot/dts/qcom'
                board.mkdir(parents=True)
                dts = board / 'board.dts'
                (linux / 'Documentation/devicetree/bindings/power/supply').mkdir(parents=True)
                for name in ('rx1619-mailbox.h', 'qcom_pm8150b_rx_diag.c'):
                    shutil.copy2(POWER / name, supply)
                runpy.run_path(str(KERNEL / 'drivers/power/wireless/50-wireless-rx.py'), init_globals=dict(
                    os=SimpleNamespace(environ={'CSOT_RX_PROFILE': profile}), here=KERNEL,
                    linux=linux, inputs=LAB, board=board, csot=dts,
                    append=lambda path, text: path.write_text(text, encoding='utf-8')))
                self.assertEqual((supply / 'rx1619.c').is_file(), profile != 'off')
                self.assertEqual(dts.is_file(), profile != 'off')
                if profile != 'off':
                    check(supply)


if __name__ == '__main__':
    unittest.main()
