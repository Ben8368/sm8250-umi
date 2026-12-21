"""Add the independent chip and Umi board owner as one guarded PPS path."""
from shutil import copy2
import subprocess
from source_layout import POWER_GROUPS, POWER_RULES

power = inputs / 'kernel/power'
dest = linux / 'drivers/power/supply/umi-wired'
for group in ('umi-bq25970', 'bq25970_core'):
    for unit in POWER_GROUPS[group]:
        copy2(power / (unit + '.c'), dest)
copy2(here / 'drivers/power/wired/bq25970-boot-watchdog.h', dest)
subprocess.run(['patch', '--batch', '--forward', '--fuzz=0', '--no-backup-if-mismatch',
                '-i', here / 'drivers/power/wired/bq25970-boot-watchdog.patch',
                dest / 'bq25970_i2c.c'], check=True)
source_pin = work / 'kernel-source.tsv'
if source_pin.is_file() and source_pin.read_text().split()[0].startswith('7.3.'):
    subprocess.run(['git', '-C', linux, 'apply',
                    here / 'drivers/power/wired/thermal-cooling-7.3.patch'], check=True)
subprocess.run(['patch', '--batch', '--forward', '--fuzz=0', '--no-backup-if-mismatch',
                '-i', here / 'drivers/power/wired/bq25970-fault-log.patch',
                dest / 'bq25970_sample.c'], check=True)
for rule in POWER_RULES:
    if ('BQ25970_CORE' in rule or 'bq25970_charger-y' in rule
            or 'CONFIG_CHARGER_UMI_BQ25970_PPS' in rule
            or (lab and ('CONFIG_CHARGER_UMI_RX1619' in rule or 'CONFIG_UMI_RX_' in rule))):
        append(dest / 'Makefile', rule)
copy2(power / 'Kconfig', dest / 'Kconfig')
for name in ('ti,bq25970.yaml', 'xiaomi,umi-bq25970.yaml'):
    copy2(power / 'bindings' / name, linux / 'Documentation/devicetree/bindings/power/supply')
copy2(power / 'umi-pps.dtsi', board)
if not lab:
    subprocess.run(['patch', '--batch', '--forward', '--fuzz=0', '--no-backup-if-mismatch',
                    '-i', here / 'drivers/power/wired/native-pps-dts.patch', board / 'umi-pps.dtsi'], check=True)
append(csot, '#include "umi-pps.dtsi"')
