#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build and publish a U-Boot EFI slot for an installed official fnOS kernel."""
import argparse
from contextlib import contextmanager, nullcontext
import gzip
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import tempfile
import uuid

import umi_slot_bootargs as bootargs

if "/usr/sbin" not in os.environ.get("PATH", ""):
    os.environ["PATH"] = "/usr/sbin:/sbin:" + os.environ.get("PATH", "")

HERE = Path(__file__).resolve().parent
REPO = Path(__file__).resolve().parents[3]
COMPAT = runpy.run_path(str(HERE / 'umi_official_compat.py'))
BSP = runpy.run_path(str(HERE / 'official_c1193_bsp.py'))
INITRD = runpy.run_path(str(HERE / 'umi_uboot_initrd.py'))
PUBLISH = runpy.run_path(str(REPO / 'boot/loaders/u-boot/publish-slot.py'))
ZSTD_MAGIC = b'\x28\xb5\x2f\xfd'


def output(*cmd):
    return subprocess.check_output(cmd, text=True).strip()


def sha(path):
    import hashlib
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def root_uuid(slot_root):
    value = output('findmnt', '-n', '-o', 'UUID', '--target', '/').strip().lower()
    if str(uuid.UUID(value)) != value:
        raise ValueError('unexpected root filesystem UUID')
    return value


def canonical_dtb(reference, dest):
    if reference.is_symlink() or not reference.is_file():
        raise ValueError('reference DTB is missing')
    shutil.copyfile(reference, dest)
    base = ['qcom,kona-mtp', 'qcom,kona', 'qcom,mtp']
    compatible = output('fdtget', '-t', 's', str(dest), '/', 'compatible').split()
    if compatible == base:
        output('fdtput', '-t', 's', str(dest), '/', 'compatible', *base, 'qcom,sm8250')
    elif compatible != base + ['qcom,sm8250']:
        raise ValueError('unexpected Umi reference DTB compatible')
    stale = {'bootargs', 'linux,initrd-start', 'linux,initrd-end', 'rng-seed', 'kaslr-seed'}
    if (output('fdtget', '-t', 's', str(dest), '/', 'model')
            != 'Qualcomm Technologies, Inc. xiaomi umi'
            or output('fdtget', '-t', 'x', str(dest), '/', 'qcom,board-id') != '2b 0'
            or output('fdtget', '-t', 'x', str(dest), '/', 'qcom,msm-id') != '164 20001'
            or stale.intersection(output('fdtget', '-p', str(dest), '/chosen').split())):
        raise ValueError('expected a Umi runtime DTB')
    spmi = '/soc@0/spmi@c440000'
    mdss = '/soc@0/display-subsystem@ae00000'
    required = {
        f'{spmi}/pmic@0/pon@800': 'qcom,pm8998-pon',
        f'{spmi}/pmic@2/charger@1000': 'qcom,pm8150b-charger',
        f'{spmi}/pmic@2/fuel-gauge@4000': 'qcom,pm8150b-fg',
        f'{spmi}/pmic@2/adc@3100': 'qcom,spmi-adc5',
        f'{spmi}/pmic@2/typec@1500': 'qcom,pm8150b-typec',
        f'{spmi}/pmic@2/usb-vbus-regulator@1100': 'qcom,pm8150b-vbus-reg',
        '/chosen/framebuffer@9c000000': 'simple-framebuffer',
        '/soc@0/clock-controller@af00000': 'qcom,sm8250-dispcc',
        mdss: 'qcom,sm8250-mdss',
        f'{mdss}/dsi@ae94000/panel@0': 'xiaomi,umi-csot',
    }
    for node, compat in required.items():
        if (compat not in output('fdtget', '-t', 's', str(dest), node, 'compatible').split()
                or output('fdtget', '-t', 's', '-d', 'okay', str(dest), node, 'status')
                not in ('ok', 'okay')):
            raise ValueError(f'expected enabled {compat} at {node}')
    if output('fdtget', '-t', 'x', str(dest), f'{spmi}/pmic@0/pon@800',
              'mode-bootloader') != '2':
        raise ValueError('unexpected Umi PON bootloader reason')


def find_reference_dtb(tree, slot_root, override):
    if override is not None:
        return Path(override)
    installed = Path(tree) / 'usr/lib/umi/umi.dtb'
    if installed.is_file():
        return installed
    current = Path(slot_root) / 'current.bin'
    if current.is_file() and not current.is_symlink():
        data = current.read_bytes()
        if len(data) == 184 and data[:8] == b'UMISLOT1':
            slot = Path(slot_root) / 'kernels' / data[-32:].hex()
            return slot / 'umi.dtb'
    raise ValueError('missing Umi reference DTB')


def load_image(vmlinuz):
    raw = Path(vmlinuz).read_bytes()
    if raw[:2] == b'\x1f\x8b':
        image = gzip.decompress(raw)
    elif raw[:4] == ZSTD_MAGIC:
        image = subprocess.check_output(['zstd', '-dc', str(vmlinuz)])
    else:
        raise ValueError('unrecognized kernel image compression')
    if image[:2] != b'MZ' or image[56:60] != b'ARMd':
        raise ValueError('expected an AArch64 EFI Image')
    return image


@contextmanager
def build_lock():
    import fcntl

    lock = open('/var/tmp/umi-uboot-slot.lock', 'w')
    fcntl.flock(lock, fcntl.LOCK_EX)
    try:
        yield
    finally:
        lock.close()


@contextmanager
def build_workspace():
    with tempfile.TemporaryDirectory(prefix='umi-uboot-slot-', dir='/var/tmp') as directory:
        yield Path(directory)


def trial_config(config):
    settings = BSP['config_values'](config)
    for key in ('WATCHDOG', 'WATCHDOG_CORE', 'WATCHDOG_HANDLE_BOOT_ENABLED', 'WATCHDOG_SYSFS', 'EFI_STUB'):
        if settings.get(key) != 'y':
            raise ValueError('missing ' + key)
    if settings.get('QCOM_WDT') not in ('y', 'm'):
        raise ValueError('Qualcomm watchdog unavailable')
    if settings.get('WATCHDOG_NOWAYOUT') == 'y':
        raise ValueError('kernel watchdog cannot be stopped after promotion')
    if settings.get('MODULE_SIG_FORCE') == 'y':
        raise ValueError('kernel requires signed Umi modules')


def build(release, tree, slot_root, dtb=None, force=False, *, trial=False, lock_held=False,
          linux_source=REPO, check_root_uuid=None):
    if not re.fullmatch(r'[0-9][0-9A-Za-z.+_-]*-trim', release):
        raise ValueError('unexpected kernel release')
    tree, slot_root = Path(tree), Path(slot_root)
    vmlinuz = tree / 'boot' / f'vmlinuz-{release}'
    initrd = tree / 'boot' / f'initrd.img-{release}'
    modules = tree / 'usr/lib/modules' / release
    headers = tree / 'usr/src' / f'linux-headers-{release}'
    for path in (vmlinuz, modules, headers, headers / 'Module.symvers'):
        if not path.exists():
            raise ValueError(f'missing kernel input {path}')
    current = slot_root / 'current.bin'
    if current.is_file() and not current.is_symlink() and not force and not trial:
        data = current.read_bytes()
        if len(data) == 184 and data[:8] == b'UMISLOT1':
            slot = slot_root / 'kernels' / data[-32:].hex()
            meta = slot / 'boot.json'
            if meta.is_file() and all((slot / name).is_file() for name in PUBLISH['FILES']):
                if json.loads(meta.read_text()).get('release') == release:
                    return {'release': release, 'root_uuid': root_uuid(slot_root),
                            'slot': str(slot), 'skipped': 'current slot matches release'}
    if (headers / 'include/config/kernel.release').read_text().strip() != release:
        raise ValueError('headers release mismatch')
    if not initrd.is_file() and not trial:
        subprocess.run(['update-initramfs', '-c', '-k', release], check=True)
    if not initrd.is_file():
        raise ValueError('missing official initrd')
    root = check_root_uuid or root_uuid(slot_root)
    if trial:
        trial_config(tree / 'boot' / ('config-' + release))
    with (nullcontext() if lock_held else build_lock()):
        with build_workspace() as work:
            out = work / 'slot'
            out.mkdir()
            report = {'release': release, 'root_uuid': root}
            report['bsp'] = BSP['build'](Path(linux_source), tree, work / 'bsp', release)
            extra = modules / 'extra'
            extra.mkdir(parents=True, exist_ok=True)
            for name in report['bsp']['modules']:
                shutil.copyfile(work / 'bsp' / f'{name}.ko', extra / f'{name}.ko')
                (extra / f'{name}.ko').chmod(0o644)
            subprocess.run(['depmod', '-b', str(tree), release], check=True)
            report['msm_fbdev'] = COMPAT['patch_msm_fbdev'](tree, release)
            image, report['qseecom'] = COMPAT['patch_qseecom_image'](
                load_image(vmlinuz), tree, release)
            (out / 'Image').write_bytes(image)
            canonical_dtb(find_reference_dtb(tree, slot_root, dtb), out / 'umi.dtb')
            bootargs.apply(out / 'umi.dtb', tree / bootargs.CONFIG)
            if trial:
                runpy.run_path(str(HERE / 'umi_trial.py'))['reserve_page'](out / 'umi.dtb')
            firmware = COMPAT['load_firmware_tree'](tree)
            report['firmware'] = {name: __import__('hashlib').sha256(data).hexdigest()
                                  for name, data in sorted(firmware.items())}
            INITRD['build_ramdisk'](initrd, tree, release, firmware, out / 'initramfs', work,
                                    trial=trial)
            if trial:
                report['guard'] = 1
            files = {name: {'size': (out / name).stat().st_size, 'sha256': sha(out / name)}
                     for name in PUBLISH['FILES']}
            meta = dict(format=1, root_uuid=root, release=release, files=files)
            (out / 'boot.json').write_text(json.dumps(meta, indent=2) + '\n')
            report['files'] = files
            if check_root_uuid is not None:
                report['slot_digest'] = PUBLISH['record'](out, root)[-32:].hex()
                return report
            report['slot'] = str(PUBLISH['publish'](out, slot_root, root, trial=trial))
            return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['build'])
    parser.add_argument('release')
    parser.add_argument('--root', type=Path, default=Path('/'))
    parser.add_argument('--slot-root', type=Path, default=Path('/.umi-boot'))
    parser.add_argument('--dtb', type=Path)
    parser.add_argument('--report', type=Path)
    parser.add_argument('--force', action='store_true')
    args = parser.parse_args()
    report = build(args.release, args.root, args.slot_root, args.dtb, args.force)
    text = json.dumps(report, indent=2) + '\n'
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text)
    print(f"Published {args.release} slot {report['slot']}")


if __name__ == '__main__':
    main()
