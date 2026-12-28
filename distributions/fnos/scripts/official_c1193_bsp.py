# SPDX-License-Identifier: GPL-2.0-only
"""Build and audit the Umi modules against an official fnOS kernel ABI."""
import hashlib
import json
import os
from pathlib import Path
import platform
import runpy
import shutil
import subprocess

if "/usr/sbin" not in os.environ.get("PATH", ""):
    os.environ["PATH"] = "/usr/sbin:/sbin:" + os.environ.get("PATH", "")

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
    'umi-trial-memory': 'xiaomi,umi-trial',
}
CONFIG_SYMBOLS = {
    'gcc-sm8250': 'SM_GCC_8250',
    'pinctrl-sm8250': 'PINCTRL_SM8250',
    'sm8250': 'INTERCONNECT_QCOM_SM8250',
    'dispcc-sm8250': 'SM_DISPCC_8250',
    'gpucc-sm8250': 'SM_GPUCC_8250',
    'videocc-sm8250': 'SM_VIDEOCC_8250',
    'qcom-pon': 'POWER_RESET_QCOM_PON',
    'qcom-spmi-adc5': 'QCOM_SPMI_ADC5',
    'qcom-refgen-regulator': 'REGULATOR_QCOM_REFGEN',
    'qcom_usb_vbus-regulator': 'REGULATOR_QCOM_USB_VBUS',
    'qcom_pmic_tcpm': 'TYPEC_QCOM_PMIC',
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


def config_values(path):
    values = {}
    if not path.is_file():
        return values
    for line in path.read_text().splitlines():
        if line.startswith('CONFIG_') and '=' in line:
            key, value = line.split('=', 1)
            values[key[7:]] = value
    return values


def check_versions(text, symvers):
    rows = [line.split() for line in text.splitlines()]
    if not rows or any(len(row) != 2 or symvers.get(row[1]) != row[0] for row in rows):
        raise ValueError('missing or mismatched module symbol versions')
    return len(rows)


def stage_sources(linux, work, lock, root=REPO, active=None):
    active = list(NAMES) if active is None else list(active)
    paths = lambda relative: root / relative
    device = paths('devices/xiaomi/umi/kernel')
    display90 = paths('platforms/qualcomm/sm8250/sources/display-90')
    power = display90 / 'kernel/power'
    display = display90 / 'kernel/display'
    pon_patch = device / 'drivers/power/c1193-pon-reboot.patch'
    adc5 = runpy.run_path(str(display90 / 'tools/apply_adc5_fix.py'))
    for name, digest in lock['files'].items():
        dest = work / Path(name).name
        shutil.copyfile(linux / name, dest)
        if sha(dest) != digest:
            raise ValueError(f'Linux source mismatch: {name}')

    adc = work / 'qcom-spmi-adc5.c'
    adc.write_bytes(adc5['transform'](adc.read_bytes()))
    subprocess.run(['patch', '--batch', '--forward', '--fuzz=0', '-p1',
                    '-i', pon_patch], cwd=work, check=True)

    power_files = {stem + '.c' for name in ('qcom_fg', 'qcom_pm8150b_charger')
                   for stem in COMPOSITES[name]}
    power_files.update(POWER_LAYOUT['POWER_HEADERS'])
    sources = {}
    for directory, names in (
            (power, sorted(power_files)),
            (device / 'drivers/boot', ('umi-trial-memory.c',)),
            (display, ('panel-xiaomi-umi-csot.c', 'umi_csot_commands.h', 'umi_csot_rate_90.h'))):
        for name in names:
            dest = work / name
            shutil.copyfile(directory / name, dest)
            sources[str((directory / name).relative_to(root))] = sha(dest)
    for path in (pon_patch, display90 / 'tools/apply_adc5_fix.py',
                 display90 / 'kernel/power/adc5_configure.inc'):
        sources[str(path.relative_to(root))] = sha(path)

    rules = ['obj-m := ' + ' '.join(n + '.o' for n in active),
             'ccflags-y += -I$(src)']
    for name, stems in COMPOSITES.items():
        rules.append(name + '-y := ' + ' '.join(stem + '.o' for stem in stems))
    (work / 'Makefile').write_text('\n'.join(rules) + '\n')
    return sources


def build(linux, tree, work, release, root=REPO, skip_builtin=True):
    root = Path(root)
    lock = json.loads((root / 'devices/xiaomi/umi/kernel/sm8250-bsp.lock').read_text())
    config = config_values(tree / 'boot' / f'config-{release}') if skip_builtin else {}
    skipped = sorted(name for name, symbol in CONFIG_SYMBOLS.items()
                     if config.get(symbol) == 'y')
    active = [name for name in NAMES if name not in skipped]
    work.mkdir()
    sources = stage_sources(linux, work, lock, root, active)
    headers = tree / 'usr/src' / f'linux-headers-{release}'
    if platform.machine() == 'aarch64':
        env, cross = dict(os.environ, SOURCE_DATE_EPOCH='0'), ''
    else:
        env, cross = dict(os.environ, QEMU_LD_PREFIX='/usr/aarch64-linux-gnu', SOURCE_DATE_EPOCH='0'), 'aarch64-linux-gnu-'
    # Kbuild can express $(src) relative to the working directory. Map the
    # absolute build path in both the driver and the generated module objects.
    prefix_map = f'-ffile-prefix-map={work.resolve()}=/usr/src/umi-bsp'
    env['KCFLAGS'] = ' '.join(flag for flag in (env.get('KCFLAGS'), prefix_map) if flag)
    subprocess.run(['make', '-C', str(headers), f'M={work}', 'ARCH=arm64',
                    f'CROSS_COMPILE={cross}', f'-j{os.cpu_count() or 1}', 'modules'],
                   check=True, env=env)
    symvers = {}
    for line in (headers / 'Module.symvers').read_text().splitlines():
        crc, symbol, *_ = line.split()
        symvers[symbol] = crc

    base = tree / 'usr/lib/modules' / release
    vermagic = output('modinfo', '-F', 'vermagic', base / 'kernel/drivers/ufs/host/ufs-qcom.ko')
    if not vermagic.startswith(release + ' '):
        raise ValueError('wrong reference module')
    report = {}
    for name in active:
        compat = NAMES[name]
        path = work / (name + '.ko')
        if output('modinfo', '-F', 'vermagic', path) != vermagic or compat not in output(
                'modinfo', '-F', 'alias', path):
            raise ValueError(f'ABI or alias mismatch: {name}')
        count = check_versions(output('modprobe', '--show-modversions', path), symvers)
        report[name] = dict(sha256=sha(path), crc_rows=count, vermagic=vermagic,
                            depends=output('modinfo', '-F', 'depends', path))
    return dict(modules=report, skipped_builtin=skipped, local_sources_sha256=sources,
                patched_linux_sha256={name: sha(work / name)
                                      for name in ('qcom-pon.c', 'qcom-spmi-adc5.c')},
                pon_reboot_mode='system reboot notifier; mode-bootloader and mode-normal')
