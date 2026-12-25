#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare a new host-side Umi boot slot from a pinned native boot image."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import struct
import uuid

HERE = Path(__file__).resolve().parent
PACKER = HERE.parents[2] / 'boot/formats/android-boot-v2/pack-abl-v2.py'


def prepare(boot, expected_sha, root_uuid, dtb_override=None):
    if not re.fullmatch(r'[0-9a-f]{64}', expected_sha or ''):
        raise ValueError('expected a lowercase boot image SHA-256')
    if not root_uuid or str(uuid.UUID(root_uuid)) != root_uuid:
        raise ValueError('expected a canonical lowercase root UUID')
    data = Path(boot).read_bytes()
    if sha256(data).hexdigest() != expected_sha:
        raise ValueError('native boot image SHA-256 mismatch')
    header, kernel, initrd, dtb = runpy.run_path(str(PACKER))['split_boot'](data)
    if any(header[608:1632]):
        raise ValueError('extended boot command line is unsupported')
    options = header[64:576].split(b'\0', 1)[0].decode('ascii')
    if not re.fullmatch(r'[a-zA-Z0-9_=,:./+ -]+', options):
        raise ValueError('unsafe native boot command line')
    args = options.split()
    roots = [arg for arg in args if arg.startswith('root=')]
    if (roots != [f'root=UUID={root_uuid}'] or 'rootfstype=btrfs' not in args
            or 'rootflags=subvolid=5' not in args
            or any(arg.startswith(('rdinit=', 'init=')) for arg in args)):
        raise ValueError('native Btrfs root options do not match')
    image = gzip.decompress(kernel)
    if len(image) < 64 or image[:2] != b'MZ' or image[56:60] != b'ARMd':
        raise ValueError('expected an AArch64 Linux EFI stub Image')
    pe, = struct.unpack_from('<I', image, 60)
    if (pe + 94 > len(image) or image[pe:pe+6] != b'PE\0\0\x64\xaa'
            or image[pe+24:pe+26] != b'\x0b\x02' or image[pe+92:pe+94] != b'\x0a\0'):
        raise ValueError('expected an AArch64 Linux EFI stub Image')
    if dtb_override:
        dtb = Path(dtb_override).read_bytes()
    if len(dtb) < 40 or dtb[:4] != b'\xd0\x0d\xfe\xed':
        raise ValueError('invalid DTB header')
    total, = struct.unpack_from('>I', dtb, 4)
    if not 40 <= total <= len(dtb):
        raise ValueError('invalid DTB length')
    files = {'Image': image, 'initramfs': initrd, 'umi.dtb': dtb}
    manifest = {
        'format': 1, 'native_boot_sha256': expected_sha, 'root_uuid': root_uuid,
        'bootargs': ' '.join(args),
        'files': {name: {'size': len(value), 'sha256': sha256(value).hexdigest()}
                  for name, value in files.items()},
    }
    return files, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('boot', type=Path)
    parser.add_argument('sha256')
    parser.add_argument('root_uuid')
    parser.add_argument('output', type=Path, help='new host directory')
    parser.add_argument('--dtb', type=Path, help='override static native DTB')
    args = parser.parse_args()
    files, manifest = prepare(args.boot, args.sha256, args.root_uuid, args.dtb)
    args.output.mkdir()
    for name, data in files.items():
        (args.output / name).write_bytes(data)
    (args.output / 'boot.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    values = []
    for name, prefix in (('Image', 'image'), ('initramfs', 'initrd'), ('umi.dtb', 'dtb')):
        info = manifest['files'][name]
        values.extend((f"umi_{prefix}_size=0x{info['size']:x}",
                       f"umi_{prefix}_sha={info['sha256']}"))
    values.append('bootargs=' + manifest['bootargs'])
    (args.output / 'uboot.env').write_text('\n'.join(values) + '\n', encoding='ascii')
    print(f'Prepared {args.output}. Runtime DTB fixups and module compatibility remain unverified.')
    for value in values:
        key, setting = value.split('=', 1)
        print(f"setenv {key} '{setting}'")


if __name__ == '__main__':
    main()
