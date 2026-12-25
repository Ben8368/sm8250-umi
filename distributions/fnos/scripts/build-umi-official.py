#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build a private, offline c1193 Umi boot experiment from locked fnOS inputs."""
import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tarfile
import tempfile
import tomllib

REPO = Path(__file__).resolve().parents[3]
ISO = REPO / 'distributions/fnos/sources/fnos-arm64-uefi-iso.lock'
AUDIT = runpy.run_path(str(REPO / 'tools/verify/official-kernel-audit.py'))
SLOTS = runpy.run_path(str(REPO / 'boot/loaders/u-boot/publish-slot.py'))
BSP = runpy.run_path(str(Path(__file__).with_name('official_c1193_bsp.py')))
REL = '6.18.18.c1193-trim'
sha = AUDIT['file_sha']
EARLY = ('gcc-sm8250', 'pinctrl-sm8250', 'sm8250', 'dispcc-sm8250',
         'gpucc-sm8250', 'videocc-sm8250', 'qcom-pon', 'qcom-spmi-adc5',
         'qcom_usb_vbus-regulator', 'qcom_pmic_tcpm', 'qcom_fg', 'qcom_pm8150b_charger',
         'sd_mod', 'ufs-qcom', 'qrtr', 'libcomposite', 'usb_f_acm', 'usb_f_ncm',
         'simpledrm', 'panel-xiaomi-umi-csot', 'msm')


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
    # This archive upgrades an existing fnOS root. Only native image creation
    # may seed the physical NIC's profile. fnOS moves its IPv4 address to OVS.
    names = {'etc/NetworkManager/conf.d/90-umi-usb-setup.conf': 0o644,
             'etc/systemd/network/10-umi-usb-setup.link': 0o644,
             'usr/lib/systemd/system/umi-usb-network.service': 0o644,
             'usr/local/sbin/umi-usb-network': 0o755}
    files = {name: (overlay / name, mode) for name, mode in names.items()}
    timeout = 'etc/systemd/system/NetworkManager-wait-online.service.d/50-umi-timeout.conf'
    files[timeout] = (REPO / 'distributions/fnos/overlays/c1193' / timeout, 0o644)
    digests = {}
    with tarfile.open(destination, 'x') as tar:
        for name, (path, mode) in files.items():
            if path.is_symlink() or not path.is_file():
                raise ValueError(f'missing safe USB network support file: {name}')
            # Preserve the deployment modes even when building on a Windows mount.
            data = path.read_bytes()
            member = tarfile.TarInfo(name)
            member.mode = mode
            member.size = len(data)
            tar.addfile(member, io.BytesIO(data))
            digests[name] = hashlib.sha256(data).hexdigest()
    return digests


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


def module_dependencies(tree, name):
    base = tree / 'usr/lib/modules' / REL
    builtins = {Path(path).stem.replace('-', '_')
                for path in (base / 'modules.builtin').read_text().splitlines()}
    lines = output('modprobe', '-C', '/dev/null', '-d', tree, '-S', REL,
                   '--show-depends', name).splitlines()
    if not lines:
        raise ValueError(f'missing module {name}')
    for line in lines:
        kind, _, path = line.partition(' ')
        if kind == 'builtin' and path.strip().replace('-', '_') in builtins:
            continue
        file = Path(path.strip()).resolve()
        if (kind != 'insmod' or not file.is_relative_to(base) or not file.is_file()
                or output('modinfo', '-F', 'vermagic', file).split()[0] != REL):
            raise ValueError(f'unexpected dependency {line}')
        yield file.relative_to(base)


def prepare_early_modules(tree, stage):
    source = tree / 'usr/lib/modules' / REL
    base = stage / 'usr/lib/modules' / REL
    # depmod/modprobe provide the complete closure for vendor and BSP modules.
    dependencies = set()
    for name in EARLY:
        dependencies.update(module_dependencies(tree, name))
    for relative in sorted(dependencies):
        path = base / relative
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / relative, path)
        elif sha(path) != sha(source / relative):
            raise ValueError(f'inconsistent initrd module {relative}')
    modules = stage / 'conf/modules'
    modules.write_text('\n'.join(EARLY) + '\n' + modules.read_text())
    subprocess.run(['depmod', '-b', stage, REL], check=True)
    for name in EARLY:
        if set(module_dependencies(tree, name)) != set(module_dependencies(stage, name)):
            raise ValueError(f'incomplete initrd dependency closure for {name}')


def ramdisk(tree, stage, dest):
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
    prepare_early_modules(tree, stage)
    subprocess.run(['bash', '-euo', 'pipefail', '-c',
                    'find . -print0 | LC_ALL=C sort -z | cpio --quiet -o -0 -H newc '
                    '--owner=0:0 | zstd -q -3 -T2 -o "$1"', 'pack', dest], cwd=stage, check=True)
    listing = output('bash', '-euo', 'pipefail', '-c',
                     'zstd -dc "$1" | cpio --quiet -it', 'list', dest).splitlines()
    extra = [str(p.relative_to(stage)) for p in (base / 'extra').glob('*.ko')]
    for path in ['init', 'conf/modules', *extra]:
        if path not in listing:
            raise ValueError(f'initrd omitted {path}')


def check_runtime_dtb(dtb):
    # The ABL overlay replaces the static board compatible with Kona MTP.
    stale = {'bootargs', 'linux,initrd-start', 'linux,initrd-end', 'rng-seed', 'kaslr-seed'}
    if (output('fdtget', '-t', 's', dtb, '/', 'model') != 'Qualcomm Technologies, Inc. xiaomi umi'
            or output('fdtget', '-t', 's', dtb, '/', 'compatible') != 'qcom,kona-mtp qcom,kona qcom,mtp'
            or output('fdtget', '-t', 'x', dtb, '/', 'qcom,board-id') != '2b 0'
            or output('fdtget', '-t', 'x', dtb, '/', 'qcom,msm-id') != '164 20001'
            or stale.intersection(output('fdtget', '-p', dtb, '/chosen').split())):
        raise ValueError('expected a Umi runtime DTB')
    spmi = '/soc@0/spmi@c440000'
    mdss = '/soc@0/display-subsystem@ae00000'
    for node, compat in {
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
    }.items():
        if (compat not in output('fdtget', '-t', 's', dtb, node, 'compatible').split()
                or output('fdtget', '-t', 's', '-d', 'okay', dtb, node, 'status') not in ('ok', 'okay')):
            raise ValueError(f'expected enabled {compat} at {node}')
    if output('fdtget', '-t', 'x', dtb, f'{spmi}/pmic@0/pon@800', 'mode-bootloader') != '2':
        raise ValueError('unexpected Umi PON bootloader reason')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('trimfs', 'linux', 'reference_slot', 'output'):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    out = args.output.resolve()
    source = args.reference_slot
    root = json.loads((source / 'boot.json').read_text())['root_uuid']
    SLOTS['record'](source, root)
    dtb = source / 'umi.dtb'
    check_runtime_dtb(dtb)
    out.mkdir(mode=0o700)
    tree, work, slot = out / 'tree', out / 'bsp', out / 'slot'
    report = extract(args.trimfs, tree)
    report['project_revision'] = output('git', '-C', REPO, 'rev-parse', 'HEAD')
    report['project_dirty'] = bool(output('git', '-C', REPO, 'status', '--porcelain'))
    report['project_inputs_sha256'] = {
        path.name: sha(path) for path in (Path(__file__), Path(BSP['__file__']), BSP['BSP'])
    }
    report['profile'] = 'experimental-fnos-c1193'
    report['bsp'] = BSP['build'](args.linux, tree, work, REL)
    report['linux'] = json.loads(BSP['BSP'].read_text())['revision']
    report['compiler'] = output('aarch64-linux-gnu-gcc', '--version').splitlines()[0]
    report['scope'] = 'host assembly only; runtime DTB, hardware, rootfs and OTA unverified'
    slot.mkdir()
    image = gzip.decompress((tree / 'boot' / f'vmlinuz-{REL}').read_bytes())
    (slot / 'Image').write_bytes(image)
    shutil.copyfile(dtb, slot / 'umi.dtb')
    # The existing Umi root deliberately omits the vendor module directory.
    # Keep the complete matching tree alongside the slot, never install it here.
    modules = tree / 'usr/lib/modules' / REL
    extra = modules / 'extra'
    extra.mkdir()
    for name in BSP['NAMES']:
        shutil.copyfile(work / (name + '.ko'), extra / (name + '.ko'))
    (tree / 'lib').symlink_to('usr/lib')
    subprocess.run(['depmod', '-b', tree, REL], check=True)
    ramdisk(tree, out / 'initrd', slot / 'initramfs')
    report['early_modules'] = EARLY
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
