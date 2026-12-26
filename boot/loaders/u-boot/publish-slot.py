#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Publish one offline Umi EFI slot on a trusted local Linux filesystem."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import struct
import tempfile
import uuid

FILES = {'Image': 128 << 20, 'initramfs': 128 << 20, 'umi.dtb': 2 << 20}


def record(source, root):
    meta = json.loads((source / 'boot.json').read_text(encoding='utf-8'))
    if (meta['format'] != 1 or str(uuid.UUID(root)) != root or meta['root_uuid'] != root
            or meta['files'].keys() != FILES.keys()):
        raise ValueError('unexpected slot format, files or root UUID')
    body = bytearray(b'UMISLOT1' + root.encode('ascii'))
    for name, limit in FILES.items():
        path = source / name
        if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= limit:
            raise ValueError(f'invalid {name} file or size')
        data = path.read_bytes()
        digest = sha256(data)
        if meta['files'][name] != {'size': len(data), 'sha256': digest.hexdigest()}:
            raise ValueError(f'{name} does not match boot.json')
        if name == 'Image':
            pe = int.from_bytes(data[60:64], 'little')
            if (data[:2] != b'MZ' or data[56:60] != b'ARMd' or pe < 64
                    or data[pe:pe+6] != b'PE\0\0\x64\xaa' or data[pe+24:pe+26] != b'\x0b\x02'
                    or data[pe+92:pe+94] != b'\x0a\0'):
                raise ValueError('expected an AArch64 EFI Image')
        if name == 'umi.dtb' and (data[:4] != b'\xd0\x0d\xfe\xed'
                                  or not 40 <= int.from_bytes(data[4:8], 'big') <= len(data)):
            raise ValueError('invalid DTB')
        body.extend(struct.pack('>I32s', len(data), digest.digest()))
    return bytes(body) + sha256(body).digest()


def sync_dir(path):
    fd = os.open(path, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def replace(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            os.replace(tmp, path)
            sync_dir(path.parent)
        finally:
            tmp.unlink(missing_ok=True)


def manifest_slot(data, kernels, root, label):
    if len(data) != 184:
        raise ValueError(f'corrupt {label} slot manifest')
    slot = kernels / data[-32:].hex()
    if slot.is_symlink() or record(slot, root) != data:
        raise ValueError(f'corrupt {label} slot')
    return slot


def recover_pending(target, kernels, root):
    pending = target / 'pending.bin'
    if not pending.exists():
        return
    current = target / 'current.bin'
    previous = target / 'previous.bin'
    if pending.is_symlink() or current.is_symlink() or previous.is_symlink():
        raise ValueError('unsafe slot manifest')
    pending_data = pending.read_bytes()
    manifest_slot(pending_data, kernels, root, 'pending')
    current_data = current.read_bytes() if current.exists() else b''
    if current_data:
        manifest_slot(current_data, kernels, root, 'current')
        if current_data != pending_data:
            replace(previous, pending_data)
    pending.unlink()
    sync_dir(target)


def publish(source, target, root, *, trial=False, expected_current=None):
    import fcntl

    expected = record(source, root)
    kernels = target / 'kernels'
    if target.is_symlink() or kernels.is_symlink():
        raise ValueError('unsafe destination')
    target.mkdir(exist_ok=True)
    sync_dir(target.parent)
    lock = os.open(target, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        kernels.mkdir(exist_ok=True)
        sync_dir(target)
        new = kernels / expected[-32:].hex()
        current = target / 'current.bin'
        if new.is_symlink():
            raise ValueError('unsafe slot path')
        recover_pending(target, kernels, root)
        candidate = target / 'trial.bin'
        if candidate.is_symlink() or (candidate.exists() and
                                      (not trial or candidate.read_bytes() != expected)):
            raise ValueError('unresolved trial slot')
        if (trial or expected_current is not None) and not current.is_file():
            raise ValueError('a trial requires a stable current slot')
        previous = target / 'previous.bin'
        pending = target / 'pending.bin'
        if current.is_symlink() or previous.is_symlink() or pending.is_symlink():
            raise ValueError('unsafe slot manifest')
        if not new.exists():
            stage = Path(tempfile.mkdtemp(dir=kernels))
            try:
                for name in (*FILES, 'boot.json'):
                    with (source / name).open('rb') as src, (stage / name).open('xb') as dst:
                        shutil.copyfileobj(src, dst)
                        dst.flush()
                        os.fsync(dst.fileno())
                if record(stage, root) != expected:
                    raise ValueError('slot changed while staging')
                sync_dir(stage)
                stage.rename(new)
                sync_dir(kernels)
            finally:
                if stage.exists():
                    shutil.rmtree(stage)
        if record(new, root) != expected:
            raise ValueError('existing slot does not match')
        # A retry may find a slot directory left by an interrupted rename.
        # Persist that entry before exposing it through a boot pointer.
        sync_dir(kernels)
        if current.exists():
            old = current.read_bytes()
            if expected_current is not None and old != expected_current:
                raise ValueError('current changed before publication')
            manifest_slot(old, kernels, root, 'current')
            if trial:
                if old == expected:
                    raise ValueError('trial matches current')
                replace(candidate, expected)
                return new
            if old == expected:
                return new
            # Save the outgoing current manifest so a retry can finish previous
            # if publication stops after current is replaced.
            replace(pending, old)
            replace(current, expected)
            replace(previous, old)
            pending.unlink()
            sync_dir(target)
        else:
            replace(current, expected)
        return new
    finally:
        os.close(lock)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='prepared slot with boot.json')
    parser.add_argument('target', type=Path, help='offline .umi-boot directory')
    parser.add_argument('root_uuid', help='expected Btrfs UUID')
    args = parser.parse_args()
    print(publish(args.source, args.target, args.root_uuid))
