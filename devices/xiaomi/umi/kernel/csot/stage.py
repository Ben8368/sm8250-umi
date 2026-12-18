"""Stage profile fragments only inside build.sh's new Linux work directory."""
import os
import runpy
import subprocess
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
work = Path(sys.argv[1]).resolve()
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
steps = ['60-display.py', '10-pd.py', '20-pps.py', '30-watchdog.py']
if lab:
    steps = ['10-pd.py', '20-pps.py', '30-watchdog.py', '40-nfc.py', '50-wireless-rx.py', '60-display.py']
if not lab:
    subprocess.run(['patch', '-p1', '--batch', '--forward', '--fuzz=0',
                    '--no-backup-if-mismatch', '-i', here / 'umi-ufs-exfat.patch'],
                   cwd=linux, check=True)
if os.environ.get('CSOT_TOUCH') == 'st-fts':
    steps.append('65-touch.py')
if os.environ.get('CSOT_AUDIO') == '1':
    steps.append('70-audio.py')
if os.environ.get('CSOT_MODEM') == '1':
    steps.append('75-modem.py')
for name in steps:
    runpy.run_path(str(here / name), init_globals=globals().copy())

checks = runpy.run_path(str(here / 'charging-staged-check.py'))
checks['check_stage'](linux, inputs, os.environ.get('CSOT_RX_PROFILE', 'off'))
