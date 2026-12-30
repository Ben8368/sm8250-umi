"""Stage profile fragments only inside build.sh's new Linux work directory."""
import os
import runpy
import subprocess
import sys
from pathlib import Path

kernel = Path(__file__).resolve().parents[1]
work = Path(sys.argv[1]).resolve()
out = work / sys.argv[2]
linux = work / 'linux'
linux_rev = (work / 'kernel-source.tsv').read_text().split()[1]
inputs = work / 'source-inputs'
board = linux / 'arch/arm64/boot/dts/qcom'
csot = board / 'sm8250-xiaomi-umi-csot.dts'
sys.path.insert(0, str(inputs / 'tools'))


def append(path, text):
    with path.open('a', encoding='utf-8') as stream:
        stream.write('\n' + text.rstrip() + '\n')


lab = os.environ.get('CSOT_LAB', '0') == '1'
# Native display replaces the board DTS with the verified flattened donor.
display = 'drivers/display/csot/60-display.py'
wired = ['drivers/power/wired/' + name for name in
         ('05-stability.py', '10-pd.py', '20-pps.py', '30-watchdog.py')]
if lab:
    steps = [*wired, 'drivers/nfc/40-nfc.py', 'drivers/power/wireless/50-wireless-rx.py', display]
else:
    steps = [display, *wired]
    subprocess.run(['patch', '-p1', '--batch', '--forward', '--fuzz=0',
                    '--no-backup-if-mismatch', '-i', kernel / 'drivers/storage/umi-ufs-exfat.patch'],
                   cwd=linux, check=True)
if os.environ.get('CSOT_TOUCH') == 'st-fts':
    steps.append('drivers/touch/65-touch.py')
if os.environ.get('CSOT_AUDIO') == '1':
    steps.append('drivers/audio/70-audio.py')
if os.environ.get('CSOT_MODEM') == '1':
    steps.append('drivers/modem/75-modem.py')
for name in steps:
    runpy.run_path(str(kernel / name), init_globals=dict(globals(), here=kernel))

if not lab:
    # ABL may rewrite root compatibility. Mark only this board's internal UFS.
    append(csot, '&{/soc@0/ufshc@1d84000} { xiaomi,umi-reserved-luns; };')

if os.environ.get('CSOT_RECOVERY') == '1':
    # KMS supplies the console independently of the Adreno rendering device.
    append(csot, '&{/soc@0/gpu@3d00000} { status = "disabled"; };')

checks = runpy.run_path(str(kernel / 'drivers/power/charging-staged-check.py'))
checks['check_stage'](linux, inputs, os.environ.get('CSOT_RX_PROFILE', 'off'))
