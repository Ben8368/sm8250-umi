#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build a fixed, experimental U-Boot environment for a persistent boot test."""
import argparse
from pathlib import Path
import re
import uuid

HERE = Path(__file__).resolve().parent


def make_environment(slot_env):
    entries = {}
    for line in slot_env.splitlines():
        key, sep, value = line.partition('=')
        if not sep or key in entries:
            raise ValueError('invalid or duplicate slot setting')
        entries[key] = value
    expected = {f'umi_{name}_{field}' for name in ('image', 'initrd', 'dtb')
                for field in ('size', 'sha')} | {'bootargs'}
    if set(entries) != expected:
        raise ValueError('unexpected slot settings')
    for name, limit in (('image', 0x8000000), ('initrd', 0x8000000), ('dtb', 0x200000)):
        size, digest = entries[f'umi_{name}_size'], entries[f'umi_{name}_sha']
        if (not re.fullmatch(r'0x[0-9a-f]+', size) or not 0 < int(size, 16) <= limit
                or not re.fullmatch(r'[0-9a-f]{64}', digest)):
            raise ValueError(f'invalid {name} size or digest')
    args = entries['bootargs']
    roots = [arg for arg in args.split() if arg.startswith('root=')]
    if (not re.fullmatch(r'[a-zA-Z0-9_=,:./+ -]+', args)
            or len(roots) != 1 or not roots[0].startswith('root=UUID=')
            or any(arg.startswith(('init=', 'rdinit=')) for arg in args.split())
            or 'rootfstype=btrfs' not in args.split() or 'rootflags=subvolid=5' not in args.split()):
        raise ValueError('invalid native boot arguments')
    root_uuid = roots[0].removeprefix('root=UUID=')
    if str(uuid.UUID(root_uuid)) != root_uuid:
        raise ValueError('invalid root UUID')
    base = [line for line in (HERE / 'umi.env').read_text().splitlines()
            if not line.startswith(('bootcmd=', 'bootdelay='))]
    return '\n'.join([*base, *(HERE / 'efi-lab.env').read_text().splitlines(), slot_env.rstrip(),
                      'bootdelay=3', 'bootcmd=run serial_gadget; run umi_efi_persist',
                      'umi_efi_persist=setenv umi_dev 0:22 && setenv umi_image_addr ${kernel_addr_r} '
                      '&& setenv umi_initrd_addr ${ramdisk_addr_r} && setenv umi_dtb_addr ${fdt_addr_r} '
                      '&& ufs init && scsi scan && run umi_efi_current', ''])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('slot_env', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    result = make_environment(args.slot_env.read_text(encoding='ascii'))
    args.output.write_text(result, encoding='ascii')


if __name__ == '__main__':
    main()
