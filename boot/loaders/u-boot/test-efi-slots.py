#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise Umi slot lookup and payload verification in a Linux U-Boot sandbox."""
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
import sys
import uuid

HERE = Path(__file__).resolve().parent
publish = runpy.run_path(str(HERE / 'publish-slot.py'))['publish']
fixture = runpy.run_path(str(HERE / 'test-prepare-slot.py'))
ROOT = fixture['ROOT']


def run(sandbox, out):
    out.mkdir()
    source, volume = out / 'slot', out / 'volume'
    source.mkdir()
    volume.mkdir()
    boot = out / 'boot.img'
    data = fixture['fixture']()
    boot.write_bytes(data)
    files, meta = fixture['SLOT']['prepare'](boot, sha256(data).hexdigest(), ROOT)
    target = volume / '.umi-boot'
    for version in (b'first', b'second'):
        files['initramfs'] = version
        for name, value in files.items():
            (source / name).write_bytes(value)
            meta['files'][name] = {'sha256': sha256(value).hexdigest(), 'size': len(value)}
        (source / 'boot.json').write_text(json.dumps(meta))
        current = publish(source, target, ROOT)
    disk = out / 'disk.img'
    with disk.open('xb') as f:
        f.truncate(160 << 20)
    subprocess.run(['sgdisk', '-n', '7:2048:+144M', '-c', '7:userdata', disk], check=True)
    commands = [f'host bind 0 {disk}', 'setenv umi_image_addr 1000000',
                'setenv umi_initrd_addr 2000000', 'setenv umi_dtb_addr 3000000']
    for line in (HERE / 'efi-lab.env').read_text().splitlines():
        if line.startswith(('umi_efi_image=', 'umi_efi_initrd=', 'umi_efi_dtb=')):
            name, value = line.replace(' scsi ', ' host ').split('=', 1)
            commands.append(f"setenv {name} '{value}'")
    for slot in ('current', 'previous'):
        commands.append(f'if umi_slot {slot} && run umi_efi_image && run umi_efi_initrd '
                        f'&& run umi_efi_dtb; then echo VERIFIED-{slot} ${{umi_initrd_sha}}; fi')
    commands.append('poweroff')
    for case in ('valid', 'bad-record', 'wrong-root', 'bad-image'):
        fs = out / f'{case}.btrfs'
        with fs.open('xb') as f:
            f.truncate(144 << 20)
        config = target / 'current.bin'
        original = config.read_bytes()
        if case == 'bad-record':
            config.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
        if case == 'bad-image':
            (current / 'initramfs').write_bytes(b'broken')
        fsid = str(uuid.uuid4()) if case == 'wrong-root' else ROOT
        subprocess.run(['mkfs.btrfs', '-q', '-U', fsid, '-r', volume, fs], check=True)
        config.write_bytes(original)
        subprocess.run(['dd', f'if={fs}', f'of={disk}', 'bs=1M', 'seek=1',
                        'conv=notrunc', 'status=none'], check=True)
        result = subprocess.run([sandbox / 'u-boot', '-d', sandbox / 'u-boot.dtb',
                                 '-c', '; '.join(commands)], cwd=out, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, timeout=30)
        (out / f'{case}.log').write_bytes(result.stdout)
        log = result.stdout.decode(errors='replace')
        for slot, value in (('current', b'second'), ('previous', b'first')):
            expected = case == 'valid' or (slot == 'previous' and case != 'wrong-root')
            marker = f'VERIFIED-{slot} '
            if (result.returncode or (marker in log) != expected or
                    (expected and marker + sha256(value).hexdigest() not in log)):
                raise ValueError(f'{case}/{slot} unexpected result, see {out}/{case}.log')
        print(f'{case} OK')


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
