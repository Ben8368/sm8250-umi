#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Install one verified c1193 EFI slot into a fresh fnOS staging root."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import uuid as uuidlib

HERE = Path(__file__).resolve().parent
PUBLISH = runpy.run_path(str(HERE.parents[2] / 'boot/loaders/u-boot/publish-slot.py'))
TRIAL = runpy.run_path(str(HERE / 'umi_trial.py'))
RELEASE = '6.18.18.c1193-trim'
PACKAGES = {
    f'linux-image-{RELEASE}', f'linux-headers-{RELEASE}',
    f'linux-modules-trim-{RELEASE}', 'linux-image-arm64',
    'linux-headers-arm64', 'linux-modules-trim-extra', 'trim',
}
TRIAL_PATH = 'usr/lib/umi/distributions/fnos/scripts/umi_ota_trial.py'
EXECUTABLE_FILES = frozenset({'etc/kernel/postinst.d/zz-umi-uboot-slot'})
UNITS = ('umi-ota-enroll.service', 'umi-ota-stage.service', 'umi-ota-confirm.service')
SOCKET = 'umi-ota-status.socket'
SOCKET_SERVICE = 'umi-ota-status@.service'
KERNEL_BOOT_PREFIXES = ('config-', 'vmlinuz-', 'initrd.img-')
BOOT_FILES = (f'config-{RELEASE}', f'vmlinuz-{RELEASE}', f'initrd.img-{RELEASE}')


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def installed_kernel_packages(root):
    status = root / 'var/lib/dpkg/status'
    if status.is_symlink() or not status.is_file():
        raise ValueError('fresh fnOS root is missing its dpkg database')
    installed = set()
    for stanza in status.read_text(encoding='utf-8').split('\n\n'):
        fields = dict(line.split(': ', 1) for line in stanza.splitlines() if ': ' in line)
        if (fields.get('Status') == 'install ok installed' and
                fields.get('Package', '').startswith(('linux-image-', 'linux-headers-',
                                                      'linux-modules-trim-', 'trim'))):
            installed.add(fields['Package'])
    return installed


def verify_bundle(bundle):
    base = Path(bundle)
    sums = base / 'usr/lib/umi/SHA256SUMS'
    if sums.is_symlink() or not sums.is_file():
        raise ValueError('trial tools bundle has no SHA256SUMS')
    for line in sums.read_text(encoding='ascii').splitlines():
        match = re.fullmatch(r'([0-9a-f]{64})  ([A-Za-z0-9_./+@-]+)', line)
        if not match:
            raise ValueError('malformed trial tools manifest')
        relative = Path(match.group(2))
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('unsafe trial tools manifest path')
        path = base / relative
        if path.is_symlink() or not path.is_file() or sha(path) != match.group(1):
            raise ValueError(f'trial tools manifest mismatch: {relative}')
    for unit in (*UNITS, SOCKET, SOCKET_SERVICE):
        path = base / 'etc/systemd/system' / unit
        if path.is_symlink() or not path.is_file():
            raise ValueError(f'missing U-Boot OTA unit: {unit}')
    script = base / TRIAL_PATH
    if script.is_symlink() or not script.is_file():
        raise ValueError('trial tools bundle has no OTA enrollment script')


def copy_tree(source, target):
    if target.exists() or target.is_symlink():
        raise ValueError(f'refusing to overwrite existing path: {target}')
    shutil.copytree(source, target, symlinks=True)


def install_bundle_files(root, bundle):
    for path in sorted(bundle.rglob('*')):
        relative = path.relative_to(bundle)
        target = root / relative
        if path.is_dir() and not path.is_symlink():
            if target.is_symlink():
                raise ValueError(f'unsafe fnOS path: {relative}')
            target.mkdir(mode=0o755, parents=True, exist_ok=True)
            target.chmod(0o755)
        elif path.is_file() and not path.is_symlink():
            target.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
            mode = 0o755 if relative.as_posix() in EXECUTABLE_FILES else 0o644
            if target.exists() or target.is_symlink():
                if (target.is_symlink() or not target.is_file() or sha(target) != sha(path)):
                    raise ValueError(f'fnOS overlay differs from trial bundle: {relative}')
                target.chmod(mode)
                continue
            shutil.copyfile(path, target)
            target.chmod(mode)
        else:
            raise ValueError(f'unsupported trial tools bundle entry: {relative}')


def install(root, official, slot, bundle, root_uuid):
    root, official, slot, bundle = map(Path, (root, official, slot, bundle))
    if str(uuidlib.UUID(root_uuid)) != root_uuid:
        raise ValueError('expected a canonical lowercase root UUID')
    audit = json.loads((official / 'audit.json').read_text(encoding='utf-8'))
    if (audit.get('profile') != 'experimental-fnos-c1193' or
            audit.get('release', RELEASE) not in (None, RELEASE) or
            audit.get('trimfs_sha256') is None):
        raise ValueError('official c1193 build audit does not match')
    policy_path = root / 'etc/umi-build/rootfs-policy.json'
    if policy_path.is_symlink() or not policy_path.is_file():
        raise ValueError('fresh fnOS root is missing its rootfs policy')
    policy = json.loads(policy_path.read_text(encoding='utf-8'))
    if (policy.get('root_uuid') != root_uuid or
            policy.get('userland_source', {}).get('version') != '1.2.1011' or
            policy.get('userland_source', {}).get('trimfs_sha256') != audit['trimfs_sha256']):
        raise ValueError('fresh root does not match the locked fnOS 1.2.1011 userland')
    installed = installed_kernel_packages(root)
    release_packages = {name for name in installed if re.search(r'-6\.18\.[^-]+-trim$', name)}
    if not PACKAGES <= installed or release_packages != {
            f'linux-image-{RELEASE}', f'linux-headers-{RELEASE}',
            f'linux-modules-trim-{RELEASE}'}:
        raise ValueError('fresh fnOS package database is not c1193-only')
    verify_bundle(bundle)

    official_tree = official / 'tree'
    module_source = official_tree / 'usr/lib/modules' / RELEASE
    header_source = official_tree / 'usr/src' / f'linux-headers-{RELEASE}'
    boot_names = BOOT_FILES
    if (not (module_source / 'modules.dep').is_file() or not header_source.is_dir() or
            any(not (official_tree / 'boot' / name).is_file() for name in boot_names)):
        raise ValueError('official c1193 tree is incomplete')
    headers = root / 'usr/src' / f'linux-headers-{RELEASE}'
    for relative in ('Module.symvers', 'include/config/kernel.release', 'include/config/auto.conf'):
        installed, reference = headers / relative, header_source / relative
        if (installed.is_symlink() or reference.is_symlink() or not installed.is_file()
                or not reference.is_file() or sha(installed) != sha(reference)):
            raise ValueError(f'native base c1193 header ABI differs at {relative}')

    modules_root = root / 'usr/lib/modules'
    if modules_root.is_symlink() or not modules_root.is_dir():
        raise ValueError('fresh fnOS root has no regular module directory')
    if any(path.is_dir() and not path.is_symlink() for path in modules_root.iterdir()):
        raise ValueError('fresh fnOS root unexpectedly contains kernel module trees')
    if any(path for prefix in KERNEL_BOOT_PREFIXES for path in (root / 'boot').glob(prefix + '*')):
        raise ValueError('fresh fnOS root unexpectedly contains kernel boot files')

    installed_modules = modules_root / RELEASE
    copy_tree(module_source, installed_modules)
    boot = root / 'boot'
    boot.mkdir(exist_ok=True)
    for name in boot_names:
        shutil.copyfile(official_tree / 'boot' / name, boot / name)
        (boot / name).chmod(0o644)

    install_bundle_files(root, bundle)

    slot_meta = json.loads((slot / 'boot.json').read_text(encoding='utf-8'))
    if slot_meta.get('release') != RELEASE or slot_meta.get('root_uuid') != root_uuid:
        raise ValueError('initial slot must be the official c1193 kernel for this root UUID')
    TRIAL['reserve_page'](slot / 'umi.dtb')
    slot_meta['files']['umi.dtb'] = {
        'size': (slot / 'umi.dtb').stat().st_size,
        'sha256': sha(slot / 'umi.dtb'),
    }
    (slot / 'boot.json').write_text(json.dumps(slot_meta, indent=2) + '\n', encoding='utf-8')
    slot_root = root / '.umi-boot'
    PUBLISH['publish'](slot, slot_root, root_uuid)
    kernels = slot_root / 'kernels'
    if ([path.name for path in kernels.iterdir()] != [PUBLISH['record'](slot, root_uuid)[-32:].hex()] or
            not (slot_root / 'current.bin').is_file() or
            any((slot_root / name).exists() for name in ('previous.bin', 'trial.bin', 'requested'))):
        raise ValueError('fresh U-Boot slot inventory is not c1193-only')

    for target, units in (('multi-user', UNITS), ('sockets', (SOCKET,))):
        wants = root / f'etc/systemd/system/{target}.target.wants'
        wants.mkdir(parents=True, exist_ok=True)
        for unit in units:
            link = wants / unit
            if link.exists() or link.is_symlink():
                raise ValueError(f'unexpected pre-enabled U-Boot OTA unit: {unit}')
            link.symlink_to(Path('/etc/systemd/system') / unit)

    marker = root / 'etc/umi-ota-trial.provisioned'
    with marker.open('x'):
        marker.chmod(0o644)

    policy['ota'] = 'U-Boot c1193 stable slot with first-boot enrollment and health-gated kernel trials'
    policy['uboot_trial'] = {
        'release': RELEASE,
        'slot_digest': PUBLISH['record'](slot, root_uuid)[-32:].hex(),
        'trimfs_sha256': audit['trimfs_sha256'],
        'first_boot_enrollment': True,
    }
    policy_path.write_text(json.dumps(policy, indent=2) + '\n', encoding='utf-8')
    report = {
        'format': 1, 'root_uuid': root_uuid, 'release': RELEASE,
        'trimfs_sha256': audit['trimfs_sha256'], 'slot_digest': policy['uboot_trial']['slot_digest'],
        'module_tree_sha256': sha(installed_modules / 'modules.dep'),
        'initial_kernel_slots': [policy['uboot_trial']['slot_digest']],
        'enabled_units': [*UNITS, SOCKET],
    }
    output = root / 'etc/umi-build/uboot-trial-image.json'
    output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    output.chmod(0o644)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path, help='fresh native-rootfs.py prepare staging root')
    parser.add_argument('official', type=Path, help='build-umi-official.py output')
    parser.add_argument('slot', type=Path, help='prepared c1193 slot matching root UUID')
    parser.add_argument('bundle', type=Path, help='prepare-umi-trial.py output')
    parser.add_argument('root_uuid')
    args = parser.parse_args()
    print(json.dumps(install(args.root, args.official, args.slot, args.bundle,
                             args.root_uuid), indent=2))
