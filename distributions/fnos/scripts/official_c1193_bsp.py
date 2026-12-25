# SPDX-License-Identifier: GPL-2.0-only
"""Build and audit the Umi modules against the c1193 kernel ABI."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess

REPO = Path(__file__).resolve().parents[3]
DEVICE = REPO / 'devices/xiaomi/umi/kernel'
BSP = DEVICE / 'sm8250-bsp.lock'
PON_PATCH = DEVICE / 'drivers/power/c1193-pon-reboot.patch'
DISPLAY90 = REPO / 'platforms/qualcomm/sm8250/sources/display-90'
POWER_LAYOUT = runpy.run_path(str(DISPLAY90 / 'tools/source_layout.py'))
ADC5 = runpy.run_path(str(DISPLAY90 / 'tools/apply_adc5_fix.py'))
POWER = DISPLAY90 / 'kernel/power'
DISPLAY = DISPLAY90 / 'kernel/display'
NAMES = {
    'gcc-sm8250': 'qcom,gcc-sm8250',
    'pinctrl-sm8250': 'qcom,sm8250-pinctrl',
    'sm8250': 'qcom,sm8250-aggre1-noc',
    'dispcc-sm8250': 'qcom,sm8250-dispcc',
    'gpucc-sm8250': 'qcom,sm8250-gpucc',
    'videocc-sm8250': 'qcom,sm8250-videocc',
    'qcom-pon': 'qcom,pm8998-pon',
    'qcom_fg': 'qcom,pm8150b-fg',
    'qcom_pm8150b_charger': 'qcom,pm8150b-charger',
    'qcom-spmi-adc5': 'qcom,spmi-adc5',
    'qcom-refgen-regulator': 'qcom,sm8250-refgen-regulator',
    'qcom_usb_vbus-regulator': 'qcom,pm8150b-vbus-reg',
    'qcom_pmic_tcpm': 'qcom,pm8150b-typec',
    'panel-xiaomi-umi-csot': 'xiaomi,umi-csot',
}
COMPOSITES = {
    **{name: POWER_LAYOUT['POWER_GROUPS'][name]
       for name in ('qcom_fg', 'qcom_pm8150b_charger')},
    'qcom_pmic_tcpm': ('qcom_pmic_typec', 'qcom_pmic_typec_port',
                       'qcom_pmic_typec_pdphy', 'qcom_pmic_typec_pdphy_stub'),
}


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def output(*cmd):
    return subprocess.check_output(cmd, text=True).strip()


def check_versions(text, symvers):
    rows = [line.split() for line in text.splitlines()]
    if not rows or any(len(row) != 2 or symvers.get(row[1]) != row[0] for row in rows):
        raise ValueError('missing or mismatched module symbol versions')
    return len(rows)


def stage_sources(linux, work, lock):
    for name, digest in lock['files'].items():
        dest = work / Path(name).name
        shutil.copyfile(linux / name, dest)
        if sha(dest) != digest:
            raise ValueError(f'Linux source mismatch: {name}')

    adc = work / 'qcom-spmi-adc5.c'
    adc.write_bytes(ADC5['transform'](adc.read_bytes()))
    subprocess.run(['patch', '--batch', '--forward', '--fuzz=0', '-p1',
                    '-i', PON_PATCH], cwd=work, check=True)

    power_files = {stem + '.c' for name in ('qcom_fg', 'qcom_pm8150b_charger')
                   for stem in COMPOSITES[name]}
    power_files.update(POWER_LAYOUT['POWER_HEADERS'])
    sources = {}
    for directory, names in (
            (POWER, sorted(power_files)),
            (DISPLAY, ('panel-xiaomi-umi-csot.c', 'umi_csot_commands.h', 'umi_csot_rate_90.h'))):
        for name in names:
            dest = work / name
            shutil.copyfile(directory / name, dest)
            sources[str((directory / name).relative_to(REPO))] = sha(dest)
    for path in (PON_PATCH, DISPLAY90 / 'tools/apply_adc5_fix.py',
                 DISPLAY90 / 'kernel/power/adc5_configure.inc'):
        sources[str(path.relative_to(REPO))] = sha(path)

    rules = ['obj-m := ' + ' '.join(n + '.o' for n in NAMES),
             'ccflags-y += -I$(src)']
    for name, stems in COMPOSITES.items():
        rules.append(name + '-y := ' + ' '.join(stem + '.o' for stem in stems))
    (work / 'Makefile').write_text('\n'.join(rules) + '\n')
    return sources


def build(linux, tree, work, release):
    lock = json.loads(BSP.read_text())
    work.mkdir()
    sources = stage_sources(linux, work, lock)
    headers = tree / 'usr/src' / f'linux-headers-{release}'
    env = dict(os.environ, QEMU_LD_PREFIX='/usr/aarch64-linux-gnu')
    subprocess.run(['make', '-C', headers, f'M={work}', 'ARCH=arm64',
                    'CROSS_COMPILE=aarch64-linux-gnu-', '-j3', 'modules'], check=True, env=env)
    symvers = {}
    for line in (headers / 'Module.symvers').read_text().splitlines():
        crc, symbol, *_ = line.split()
        symvers[symbol] = crc

    base = tree / 'usr/lib/modules' / release
    vermagic = output('modinfo', '-F', 'vermagic', base / 'kernel/drivers/ufs/host/ufs-qcom.ko')
    if not vermagic.startswith(release + ' '):
        raise ValueError('wrong reference module')
    report = {}
    for name, compat in NAMES.items():
        path = work / (name + '.ko')
        if output('modinfo', '-F', 'vermagic', path) != vermagic or compat not in output(
                'modinfo', '-F', 'alias', path):
            raise ValueError(f'ABI or alias mismatch: {name}')
        count = check_versions(output('modprobe', '--show-modversions', path), symvers)
        report[name] = dict(sha256=sha(path), crc_rows=count, vermagic=vermagic,
                            depends=output('modinfo', '-F', 'depends', path))
    return dict(modules=report, local_sources_sha256=sources,
                patched_linux_sha256={name: sha(work / name)
                                      for name in ('qcom-pon.c', 'qcom-spmi-adc5.c')},
                pon_reboot_mode='system reboot notifier; mode-bootloader and mode-normal')
