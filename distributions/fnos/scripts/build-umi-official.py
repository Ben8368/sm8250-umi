#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build a private, offline c1193 Umi boot experiment from locked fnOS inputs."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import tarfile
import tempfile
import tomllib

REPO = Path(__file__).resolve().parents[3]
ISO = REPO / 'distributions/fnos/sources/fnos-arm64-uefi-iso.lock'
BSP = REPO / 'devices/xiaomi/umi/kernel/sm8250-bsp.lock'
AUDIT = runpy.run_path(str(REPO / 'tools/verify/official-kernel-audit.py'))
SLOTS = runpy.run_path(str(REPO / 'boot/loaders/u-boot/publish-slot.py'))
POWER_LAYOUT = runpy.run_path(str(REPO / 'platforms/qualcomm/sm8250/sources/display-90/tools/source_layout.py'))
POWER = REPO / 'platforms/qualcomm/sm8250/sources/display-90/kernel/power'
REL = '6.18.18.c1193-trim'
NAMES = {'gcc-sm8250': 'qcom,gcc-sm8250', 'pinctrl-sm8250': 'qcom,sm8250-pinctrl',
         'sm8250': 'qcom,sm8250-aggre1-noc', 'dispcc-sm8250': 'qcom,sm8250-dispcc',
         'gpucc-sm8250': 'qcom,sm8250-gpucc', 'videocc-sm8250': 'qcom,sm8250-videocc',
         'qcom-pon': 'qcom,pm8998-pon', 'qcom_fg': 'qcom,pm8150b-fg',
         'qcom_pm8150b_charger': 'qcom,pm8150b-charger'}
POWER_GROUPS = {name: POWER_LAYOUT['POWER_GROUPS'][name]
                for name in ('qcom_fg', 'qcom_pm8150b_charger')}
POWER_FILES = tuple(stem + '.c' for group in POWER_GROUPS.values() for stem in group) + tuple(
    POWER_LAYOUT['POWER_HEADERS'])
sha = AUDIT['file_sha']
PRELOAD = ('net/qrtr/qrtr', 'fs/configfs/configfs', 'drivers/usb/gadget/libcomposite',
           'drivers/usb/gadget/function/u_serial', 'drivers/usb/gadget/function/usb_f_acm',
           'drivers/usb/gadget/function/u_ether', 'drivers/usb/gadget/function/usb_f_ncm')


def output(*cmd):
    return subprocess.check_output(cmd, text=True).strip()


def package_inventory():
    package_query = shutil.which('dpkg-query')
    if package_query:
        return subprocess.check_output([package_query, '-W'], text=True), 'captured'
    return ('# NOT AVAILABLE: dpkg-query is not installed on the build host\n',
            'unavailable: dpkg-query not installed')


def extract_member(tar, member, path):
    """Apply normal tar semantics: the last regular member for a path wins."""
    duplicate = path.exists()
    if duplicate and (path.is_symlink() or not path.is_file()):
        raise ValueError(f'unsafe duplicate archive path: {member.name}')
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = tar.extractfile(member)
    if stream is None:
        raise ValueError(f'cannot read archive member: {member.name}')
    if not duplicate:
        with stream, path.open('xb') as dest:
            shutil.copyfileobj(stream, dest)
        path.chmod(0o755 if member.mode & 0o111 else 0o644)
        return False, False
    prior = sha(path)
    temp = None
    try:
        with stream, tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as dest:
            temp = Path(dest.name)
            shutil.copyfileobj(stream, dest)
            dest.flush()
            os.fsync(dest.fileno())
        conflict = member.size != path.stat().st_size or sha(temp) != prior
        temp.chmod(0o755 if member.mode & 0o111 else 0o644)
        os.replace(temp, path)
        return True, conflict
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def network_support_bundle(destination):
    overlay = REPO / 'devices/xiaomi/umi/rootfs-overlay'
    names = ('etc/NetworkManager/conf.d/90-umi-usb-setup.conf',
             'etc/NetworkManager/system-connections/umi-usb-setup.nmconnection',
             'etc/systemd/network/10-umi-usb-setup.link',
             'usr/lib/systemd/system/umi-usb-network.service',
             'usr/local/sbin/umi-usb-network')
    with tarfile.open(destination, 'x') as tar:
        for name in names:
            path = overlay / name
            if path.is_symlink() or not path.is_file():
                raise ValueError(f'missing safe USB network support file: {name}')
            tar.add(path, arcname=name, recursive=False)
    return {name: sha(overlay / name) for name in names}


def extract(archive, tree):
    lock = tomllib.loads(ISO.read_text())['source']
    if archive.stat().st_size != lock['trimfs_bytes'] or sha(archive) != lock['trimfs_sha256']:
        raise ValueError('unrecognized trimfs.tgz')
    prefixes = (f'usr/src/linux-headers-{REL}/', f'usr/lib/modules/{REL}/')
    boot = {f'boot/{name}-{REL}' for name in ('config', 'vmlinuz', 'initrd.img')}
    duplicate_entries = 0
    conflicting_duplicate_entries = 0
    conflicting_duplicate_paths = []
    with tarfile.open(archive, 'r|gz', bufsize=1024*1024) as tar:
        for member in tar:
            name = member.name.removeprefix('./')
            if member.isfile() and (name in boot or name.startswith(prefixes)):
                if '..' in Path(name).parts:
                    raise ValueError(name)
                path = tree / name
                duplicate, conflict = extract_member(tar, member, path)
                duplicate_entries += int(duplicate)
                conflicting_duplicate_entries += int(conflict)
                if conflict:
                    conflicting_duplicate_paths.append(name)
    report = AUDIT['audit_tree'](tree, REL)
    if (report['missing'] or report['umi']['builtin_review'] or
            report['umi']['driver_gaps'] != ['SM_GCC_8250', 'PINCTRL_SM8250',
                                             'INTERCONNECT_QCOM_SM8250']):
        raise ValueError('unexpected c1193 kernel inventory')
    report['trimfs_sha256'] = lock['trimfs_sha256']
    report['duplicate_entries'] = duplicate_entries
    report['conflicting_duplicate_entries'] = conflicting_duplicate_entries
    report['conflicting_duplicate_paths'] = conflicting_duplicate_paths
    return report


def check_versions(text, symvers):
    rows = [line.split() for line in text.splitlines()]
    if not rows or any(len(row) != 2 or symvers.get(row[1]) != row[0] for row in rows):
        raise ValueError('missing or mismatched module symbol versions')
    return len(rows)


def pwrkey_only_pon(source):
    """Drop reboot-mode registration unavailable to c1193 external modules."""
    text = source.read_text(encoding='utf-8')
    text = text.replace('#include <linux/reboot-mode.h>\n', '')
    text, struct_count = re.subn(r'\n\tstruct reboot_mode_driver reboot_mode;\n\tlong reason_shift;', '', text)
    text, callback_count = re.subn(
        r'static int qcom_pon_reboot_mode_write\(.*?\n}\n\n', '', text, count=1,
        flags=re.DOTALL)
    text, variable_count = re.subn(r'\n\tlong reason_shift;\n', '\n', text, count=1)
    text, register_count = re.subn(
        r'\n\treason_shift = \(long\)of_device_get_match_data\(&pdev->dev\);\n\n'
        r'\tif \(reason_shift != NO_REASON_SHIFT\) \{.*?\n\t\}\n', '\n', text,
        count=1, flags=re.DOTALL)
    if (struct_count != 1 or callback_count != 1 or variable_count != 1 or register_count != 1
            or 'devm_reboot_mode_register' in text or 'devm_of_platform_populate' not in text):
        raise ValueError('unexpected qcom-pon source; refusing unreviewed compatibility edit '
                         f'(matches: {struct_count}/{callback_count}/{variable_count}/{register_count})')
    source.write_text(text, encoding='utf-8')
    return sha(source)


def build(linux, tree, work):
    lock = json.loads(BSP.read_text())
    work.mkdir()
    for name, digest in lock['files'].items():
        dest = work / Path(name).name
        shutil.copyfile(linux / name, dest)
        if sha(dest) != digest:
            raise ValueError(f'Linux source mismatch: {name}')
    power_digests = {}
    for name in POWER_FILES:
        source = POWER / name
        dest = work / name
        shutil.copyfile(source, dest)
        power_digests[name] = sha(dest)
    pwrkey_pon_digest = pwrkey_only_pon(work / 'qcom-pon.c')
    rules = ['obj-m := ' + ' '.join(n + '.o' for n in NAMES),
             'qcom_fg-y := ' + ' '.join(name + '.o' for name in POWER_GROUPS['qcom_fg']),
             'qcom_pm8150b_charger-y := ' + ' '.join(
                 name + '.o' for name in POWER_GROUPS['qcom_pm8150b_charger']),
             'ccflags-y += -I$(src)']
    (work / 'Makefile').write_text('\n'.join(rules) + '\n')
    headers = tree / 'usr/src' / f'linux-headers-{REL}'
    env = dict(os.environ, QEMU_LD_PREFIX='/usr/aarch64-linux-gnu')
    subprocess.run(['make', '-C', headers, f'M={work}', 'ARCH=arm64',
                    'CROSS_COMPILE=aarch64-linux-gnu-', '-j3', 'modules'], check=True, env=env)
    symvers = {}
    for line in (headers / 'Module.symvers').read_text().splitlines():
        crc, symbol, *_ = line.split()
        symvers[symbol] = crc
    base = tree / 'usr/lib/modules' / REL
    vermagic = output('modinfo', '-F', 'vermagic', base / 'kernel/drivers/ufs/host/ufs-qcom.ko')
    if not vermagic.startswith(REL + ' '):
        raise ValueError('wrong reference module')
    report = {}
    symvers = {}
    for line in (headers / 'Module.symvers').read_text().splitlines():
        crc, symbol, *_ = line.split()
        symvers[symbol] = crc
    for name, compat in NAMES.items():
        path = work / (name + '.ko')
        if output('modinfo', '-F', 'vermagic', path) != vermagic or compat not in output(
                'modinfo', '-F', 'alias', path):
            raise ValueError(f'ABI or alias mismatch: {name}')
        count = check_versions(output('modprobe', '--show-modversions', path), symvers)
        report[name] = dict(sha256=sha(path), crc_rows=count, vermagic=vermagic,
                            depends=output('modinfo', '-F', 'depends', path))
    return dict(modules=report, power_source_sha256=power_digests,
                pwrkey_only_pon_source_sha256=pwrkey_pon_digest,
                pon_reboot_mode='unavailable: c1193 Module.symvers does not export devm_reboot_mode_register')


def prepare_early_modules(source, base, modules):
    # The ISO omits QRTR and gadget functions from its storage-oriented initrd.
    # Register QRTR before root userspace starts probing ath11k/QMI.
    for name in PRELOAD:
        rel = Path('kernel') / (name + '.ko')
        path = base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            if sha(path) != sha(source / rel):
                raise ValueError(f'inconsistent initrd module {rel}')
        else:
            shutil.copyfile(source / rel, path)
    early = ['gcc-sm8250', 'pinctrl-sm8250', 'sm8250', 'dispcc-sm8250',
             'gpucc-sm8250', 'videocc-sm8250', 'qcom_fg', 'qcom_pm8150b_charger',
             'qcom-pon', 'sd_mod', 'ufs-qcom',
             'qrtr', 'libcomposite', 'usb_f_acm', 'usb_f_ncm']
    modules.write_text('\n'.join(early) + '\n' + modules.read_text())
    return early


def ramdisk(tree, work, stage, dest):
    stage.mkdir()
    with subprocess.Popen(['zstd', '-dc', tree / 'boot' / f'initrd.img-{REL}'],
                          stdout=subprocess.PIPE) as proc:
        subprocess.run(['cpio', '--quiet', '-idm', '--no-absolute-filenames'],
                       stdin=proc.stdout, cwd=stage, check=True)
        if proc.wait():
            raise ValueError('initrd decompression failed')
    base = stage / 'usr/lib/modules' / REL
    if (stage / 'lib/modules').resolve() != base.parent or not (base / 'modules.order').is_file():
        raise ValueError('unexpected initrd layout')
    extra = base / 'extra'
    extra.mkdir()
    for name in NAMES:
        shutil.copyfile(work / (name + '.ko'), extra / (name + '.ko'))
    early = prepare_early_modules(tree / 'usr/lib/modules' / REL, base, stage / 'conf/modules')
    subprocess.run(['depmod', '-b', stage, REL], check=True)
    builtins = {Path(path).stem.replace('-', '_')
                for path in (base / 'modules.builtin').read_text().splitlines()}
    for name in early:
        lines = output('modprobe', '-C', '/dev/null', '-d', stage, '-S', REL,
                       '--show-depends', name).splitlines()
        if not lines:
            raise ValueError(f'missing initrd module {name}')
        for line in lines:
            kind, _, path = line.partition(' ')
            if kind == 'builtin' and path.strip().replace('-', '_') in builtins:
                continue
            file = Path(path.strip())
            if (kind != 'insmod' or not file.resolve().is_relative_to(base) or not file.is_file()
                    or output('modinfo', '-F', 'vermagic', file).split()[0] != REL):
                raise ValueError(f'unexpected dependency {line}')
    subprocess.run(['bash', '-euo', 'pipefail', '-c',
                    'find . -print0 | LC_ALL=C sort -z | cpio --quiet -o -0 -H newc '
                    '--owner=0:0 | zstd -q -3 -T2 -o "$1"', 'pack', dest], cwd=stage, check=True)
    listing = output('bash', '-euo', 'pipefail', '-c',
                     'zstd -dc "$1" | cpio --quiet -it', 'list', dest).splitlines()
    for path in ['init', 'conf/modules', *(str(p.relative_to(stage)) for p in extra.glob('*.ko'))]:
        if path not in listing:
            raise ValueError(f'initrd omitted {path}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('trimfs', 'linux', 'reference_slot', 'output'):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(mode=0o700)
    source = args.reference_slot
    root = json.loads((source / 'boot.json').read_text())['root_uuid']
    SLOTS['record'](source, root)
    dtb = source / 'umi.dtb'
    # The ABL overlay replaces the static board compatible with Kona MTP.
    stale = {'bootargs', 'linux,initrd-start', 'linux,initrd-end', 'rng-seed', 'kaslr-seed'}
    if (output('fdtget', '-t', 's', dtb, '/', 'model') != 'Qualcomm Technologies, Inc. xiaomi umi'
            or output('fdtget', '-t', 's', dtb, '/', 'compatible') != 'qcom,kona-mtp qcom,kona qcom,mtp'
            or output('fdtget', '-t', 'x', dtb, '/', 'qcom,board-id') != '2b 0'
            or output('fdtget', '-t', 'x', dtb, '/', 'qcom,msm-id') != '164 20001'
            or stale.intersection(output('fdtget', '-p', dtb, '/chosen').split())):
        raise ValueError('expected a Umi runtime DTB')
    tree, work, slot = out / 'tree', out / 'bsp', out / 'slot'
    report = extract(args.trimfs, tree)
    report['project_revision'] = output('git', '-C', REPO, 'rev-parse', 'HEAD')
    report['profile'] = 'experimental-fnos-c1193'
    report['bsp'] = build(args.linux, tree, work)
    report['linux'] = json.loads(BSP.read_text())['revision']
    report['compiler'] = output('aarch64-linux-gnu-gcc', '--version').splitlines()[0]
    report['scope'] = 'host assembly only; runtime DTB, hardware, rootfs and OTA unverified'
    slot.mkdir()
    image = gzip.decompress((tree / 'boot' / f'vmlinuz-{REL}').read_bytes())
    (slot / 'Image').write_bytes(image)
    shutil.copyfile(dtb, slot / 'umi.dtb')
    ramdisk(tree, work, out / 'initrd', slot / 'initramfs')
    # The existing Umi root deliberately omits the vendor module directory.
    # Keep the complete matching tree alongside the slot, never install it here.
    modules = tree / 'usr/lib/modules' / REL
    shutil.copytree(out / 'initrd/usr/lib/modules' / REL / 'extra', modules / 'extra')
    (tree / 'lib').symlink_to('usr/lib')
    subprocess.run(['depmod', '-b', tree, REL], check=True)
    bundle = out / f'modules-{REL}.tar'
    with tarfile.open(bundle, 'x') as tar:
        tar.add(modules, arcname=f'usr/lib/modules/{REL}')
    report['modules_sha256'] = sha(bundle)
    network_files = network_support_bundle(out / 'rootfs-network-overlay.tar')
    report['rootfs_network_overlay'] = dict(
        archive='rootfs-network-overlay.tar',
        sha256=sha(out / 'rootfs-network-overlay.tar'), files=network_files)
    files = {n: dict(size=(slot / n).stat().st_size, sha256=sha(slot / n)) for n in SLOTS['FILES']}
    meta = dict(format=1, root_uuid=root, release=REL, files=files)
    (slot / 'boot.json').write_text(json.dumps(meta, indent=2) + '\n')
    report['slot_digest'] = SLOTS['record'](slot, root)[-32:].hex()
    report['payload'] = files
    packages, report['package_inventory'] = package_inventory()
    (out / 'packages.tsv').write_text(packages)
    (out / 'audit.json').write_text(json.dumps(report, indent=2) + '\n')
    print('Prepared experimental slot:', slot)


if __name__ == '__main__':
    main()
