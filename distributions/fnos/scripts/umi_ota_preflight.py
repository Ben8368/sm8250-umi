#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run the device's trial conversion on a private copy of an official kernel tree."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import uuid

import umi_slot_bootargs as bootargs
import umi_trial as trial


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
REQUIRE = Path('etc/umi-ota-require-preflight')
APPROVALS = Path('etc/umi-ota-approved')


def input_hashes(tree, release, dtb):
    trial.release_name(release)
    paths = {
        'image': tree / 'boot' / ('vmlinuz-' + release),
        'initrd': tree / 'boot' / ('initrd.img-' + release),
        'config': tree / 'boot' / ('config-' + release),
        'symvers': tree / 'usr/src' / ('linux-headers-' + release) / 'Module.symvers',
        'dtb': dtb,
    }
    hashes = {}
    for kind, path in paths.items():
        with path.open('rb') as file:
            hashes[kind] = hashlib.file_digest(file, 'sha256').hexdigest()
    config = tree / bootargs.CONFIG
    hashes['bootargs'] = bootargs.parse(config.read_text(encoding='ascii')) if config.is_file() else ''
    return hashes


def require_approval(tree, release, dtb):
    if not (tree / REQUIRE).is_file():
        return
    trial.release_name(release)
    path = tree / APPROVALS / (release + '.json')
    if not path.is_file() or path.is_symlink():
        raise ValueError(f'no offline conversion approval for {release}')
    report = json.loads(path.read_text())
    if (report.get('schema') != 2 or report.get('release') != release
            or report.get('inputs') != input_hashes(tree, release, dtb)):
        raise ValueError(f'offline conversion approval does not match {release}')


def verify(release, tree, linux, dtb, root_uuid):
    trial.release_name(release)
    if str(uuid.UUID(root_uuid)) != root_uuid:
        raise ValueError('expected a canonical Btrfs root UUID')
    tree = tree.resolve(strict=True)
    if tree == Path('/'):
        raise ValueError('preflight requires an extracted offline tree')
    for name in ('boot', 'usr/lib/modules', 'usr/src'):
        if not (tree / name).resolve(strict=True).is_relative_to(tree):
            raise ValueError(f'kernel tree path escapes the offline input: {name}')
    with tempfile.TemporaryDirectory(prefix='umi-ota-preflight-') as directory:
        work = Path(directory)
        staged = work / 'root'
        staged.mkdir()
        subprocess.run(['cp', '-a', '--reflink=auto', str(tree) + '/.', staged], check=True)
        private_paths = ('boot', f'usr/lib/modules/{release}', f'usr/src/linux-headers-{release}',
                         'usr/lib/firmware', bootargs.CONFIG)
        for name in private_paths:
            base = staged / name
            for path in (base, *base.rglob('*')):
                if not path.resolve().is_relative_to(staged):
                    raise ValueError(f'kernel tree symlink escapes the private copy: {path}')
        builder = runpy.run_path(str(HERE / 'umi-uboot-slot.py'))
        inputs = input_hashes(staged, release, dtb)
        report = builder['build'](release, staged, work / 'unused', dtb, trial=True,
                                  linux_source=linux, check_root_uuid=root_uuid)
    return {'schema': 2, 'release': release, 'inputs': inputs, 'conversion': report,
            'project_sha': subprocess.check_output(
                ['git', '-C', REPO, 'rev-parse', 'HEAD'], text=True).strip()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('release')
    parser.add_argument('--tree', required=True, type=Path)
    parser.add_argument('--linux-source', required=True, type=Path)
    parser.add_argument('--dtb', required=True, type=Path)
    parser.add_argument('--root-uuid', required=True)
    parser.add_argument('--report', required=True, type=Path)
    args = parser.parse_args()
    if args.report.exists() or args.report.is_symlink():
        parser.error('report path already exists')
    report = verify(args.release, args.tree, args.linux_source.resolve(strict=True),
                    args.dtb.resolve(strict=True), args.root_uuid)
    with args.report.open('x', encoding='utf-8') as file:
        json.dump(report, file, indent=2)
        file.write('\n')


if __name__ == '__main__':
    main()
