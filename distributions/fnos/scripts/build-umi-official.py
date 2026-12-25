#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build a private, offline c1193 Umi boot experiment from locked fnOS inputs."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tarfile
import tomllib

REPO = Path(__file__).resolve().parents[3]
ISO = REPO / 'distributions/fnos/sources/fnos-arm64-uefi-iso.lock'
BSP = REPO / 'devices/xiaomi/umi/kernel/sm8250-bsp.lock'
AUDIT = runpy.run_path(str(REPO / 'tools/verify/official-kernel-audit.py'))
SLOTS = runpy.run_path(str(REPO / 'boot/loaders/u-boot/publish-slot.py'))
REL = '6.18.18.c1193-trim'
NAMES = {'gcc-sm8250': 'qcom,gcc-sm8250', 'pinctrl-sm8250': 'qcom,sm8250-pinctrl',
         'sm8250': 'qcom,sm8250-aggre1-noc'}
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


def extract(archive, tree):
    lock = tomllib.loads(ISO.read_text())['source']
    if archive.stat().st_size != lock['trimfs_bytes'] or sha(archive) != lock['trimfs_sha256']:
        raise ValueError('unrecognized trimfs.tgz')
    prefixes = (f'usr/src/linux-headers-{REL}/', f'usr/lib/modules/{REL}/')
    boot = {f'boot/{name}-{REL}' for name in ('config', 'vmlinuz', 'initrd.img')}
    with tarfile.open(archive, 'r|gz', bufsize=1024*1024) as tar:
        for member in tar:
            name = member.name.removeprefix('./')
            if member.isfile() and (name in boot or name.startswith(prefixes)):
                if '..' in Path(name).parts:
                    raise ValueError(name)
                path = tree / name
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open('xb') as dest:
                    shutil.copyfileobj(tar.extractfile(member), dest)
                path.chmod(0o755 if member.mode & 0o111 else 0o644)
    report = AUDIT['audit_tree'](tree, REL)
    if (report['missing'] or report['umi']['builtin_review'] or
            report['umi']['driver_gaps'] != ['SM_GCC_8250', 'PINCTRL_SM8250',
                                             'INTERCONNECT_QCOM_SM8250']):
        raise ValueError('unexpected c1193 kernel inventory')
    report['trimfs_sha256'] = lock['trimfs_sha256']
    return report


def check_versions(text, symvers):
    rows = [line.split() for line in text.splitlines()]
    if not rows or any(len(row) != 2 or symvers.get(row[1]) != row[0] for row in rows):
        raise ValueError('missing or mismatched module symbol versions')
    return len(rows)


def build(linux, tree, work):
    lock = json.loads(BSP.read_text())
    work.mkdir()
    for name, digest in lock['files'].items():
        dest = work / Path(name).name
        shutil.copyfile(linux / name, dest)
        if sha(dest) != digest:
            raise ValueError(f'Linux source mismatch: {name}')
    (work / 'Makefile').write_text('obj-m := ' + ' '.join(n + '.o' for n in NAMES) + '\n')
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
    for name, compat in NAMES.items():
        path = work / (name + '.ko')
        if (output('modinfo', '-F', 'vermagic', path) != vermagic or
                compat not in output('modinfo', '-F', 'alias', path) or
                output('modinfo', '-F', 'depends', path)):
            raise ValueError(f'ABI, alias or dependency mismatch: {name}')
        count = check_versions(output('modprobe', '--show-modversions', path), symvers)
        report[name] = dict(sha256=sha(path), crc_rows=count, vermagic=vermagic)
    return report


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
    early = ['gcc-sm8250', 'pinctrl-sm8250', 'sm8250', 'sd_mod', 'ufs-qcom',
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
