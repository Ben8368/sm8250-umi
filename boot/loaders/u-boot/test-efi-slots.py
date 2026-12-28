#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the Umi EFI boot policy on a private GPT/Btrfs sandbox disk."""
import argparse
from contextlib import ExitStack, contextmanager
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import subprocess
import uuid

HERE = Path(__file__).resolve().parent
publish = runpy.run_path(str(HERE / 'publish-slot.py'))['publish']


def synthetic_slots(out):
    fixture = runpy.run_path(str(HERE / 'test-prepare-slot.py'))
    root = fixture['ROOT']
    boot = out / 'boot.img'
    data = fixture['fixture']()
    boot.write_bytes(data)
    files, meta = fixture['SLOT']['prepare'](boot, sha256(data).hexdigest(), root)
    for name, version in (('previous', b'first'), ('current', b'second')):
        source = out / name
        source.mkdir()
        files['initramfs'] = version
        args = 'xiaomi,umi-bootargs = "loglevel=4 consoleblank=30";' if name == 'current' else ''
        files['umi.dtb'] = subprocess.check_output(
            ['dtc', '-I', 'dts', '-O', 'dtb'],
            input=f'/dts-v1/; / {{ chosen {{ {args} }}; }};'.encode())
        for file, value in files.items():
            (source / file).write_bytes(value)
            meta['files'][file] = {'sha256': sha256(value).hexdigest(), 'size': len(value)}
        (source / 'boot.json').write_text(json.dumps(meta))
    return out / 'current', out / 'previous'


def commands(case, real):
    # Execute the board environment. Mock UFS discovery, the EFI boundary and USB console.
    env = {}
    for file in ('efi-lab.env', 'efi-slots.env'):
        for line in (HERE / file).read_text().splitlines():
            if line and not line.startswith('#'):
                name, value = line.replace(' scsi ', ' host ').split('=', 1)
                env[name] = value
    env['umi_scan'] = 'false' if case == 'scan-failure' else 'host bind 0 disk.img'
    env['serial_gadget'] = 'echo DIAGNOSTIC'
    args = env['umi_efi_start'].removeprefix('bootefi ')
    env['umi_efi_start'] = ('echo HANDOFF ${umi_slot} ${umi_initrd_sha} ' + args +
                            ' ${bootargs}; ' + ('true' if case == 'efi-success' else 'false'))
    env['kernel_addr_r'] = '1000000'
    env['ramdisk_addr_r'] = '9000000' if real else '2000000'
    env['fdt_addr_r'] = '11000000' if real else '3000000'
    lines = [f"setenv {key} '{value}'" for key, value in env.items()]
    if case.startswith('manual-'):
        lines.append('run umi_scan && run umi_' + case.removeprefix('manual-'))
    else:
        lines.append('run bootcmd')
    return '; '.join([*lines, 'poweroff'])


def make_disk(out, volume, root, size, duplicate):
    disk, fs = out / 'disk.img', out / 'volume.btrfs'
    with disk.open('wb') as f:
        f.truncate((size + 16) << 20)
    extra = ['-n', '9:0:+4M', '-c', '9:userdata'] if duplicate else []
    subprocess.run(['sgdisk', '-n', f'7:2048:+{size}M', '-c', '7:userdata', *extra, disk],
                   check=True, stdout=subprocess.DEVNULL)
    with fs.open('wb') as f:
        f.truncate(size << 20)
    subprocess.run(['mkfs.btrfs', '-q', '-U', root, '-r', volume, fs], check=True)
    subprocess.run(['dd', f'if={fs}', f'of={disk}', 'bs=1M', 'seek=1',
                    'conv=notrunc,sparse', 'status=none'], check=True)


def check(sandbox, out, case, expected, root, real):
    result = subprocess.run([sandbox / 'u-boot', '-d', sandbox / 'u-boot.dtb',
                             '-c', commands(case, real)], cwd=out, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=60)
    path = out / f'{case}.log'
    path.write_bytes(result.stdout)
    log = result.stdout.decode(errors='replace')
    handoffs = re.findall(r'HANDOFF ([^\r\n\x1b]+)', log)
    if (result.returncode or len(handoffs) != int(expected is not None)
            or log.count('DIAGNOSTIC') != int(not case.startswith('manual-'))
            or log.count('trying previous') != int(case in FALLBACK)
            or (case == 'duplicate' and 'ambiguous userdata' not in log)
            or (case == 'scan-failure' and 'Umi:' in log)):
        raise ValueError(f'unexpected boot policy for {case}, see {path}')
    if expected:
        files = json.loads((expected / 'boot.json').read_text())['files']
        arguments = (f"kernels/{expected.name} {files['initramfs']['sha256']} "
                     f"1000000:{files['Image']['size']:x} "
                     f"{'9000000' if real else '2000000'}:{files['initramfs']['size']:x} "
                     f"{'11000000' if real else '3000000'} ")
        if not handoffs[0].startswith(arguments) or f'root=UUID={root}' not in handoffs[0].split():
            raise ValueError(f'wrong EFI inputs for {case}, see {path}')
        if not real and ('consoleblank=30' in handoffs[0].split()) != (
                (expected / 'initramfs').read_bytes() == b'second'):
            raise ValueError(f'wrong slot-specific arguments for {case}, see {path}')
    print(f'{case} OK', flush=True)


RECOVER = ('missing-record', 'bad-record', 'bad-Image', 'bad-initramfs', 'bad-umi.dtb',
           'wrong-size')
FALLBACK = RECOVER + ('wrong-root', 'both-bad', 'no-previous', 'duplicate', 'bad-args')


@contextmanager
def damaged(case, target, new, old):
    # Change only the published copies while constructing the test filesystem.
    with ExitStack() as undo:
        if case in ('missing-record', 'no-previous'):
            names = ['current'] if case == 'missing-record' else ['current', 'previous']
            for name in names:
                path = target / (name + '.bin')
                undo.callback(path.write_bytes, path.read_bytes())
                path.unlink()
        elif case == 'wrong-size':
            path = new / 'initramfs'
            stream = undo.enter_context(path.open('ab'))
            undo.callback(stream.truncate, path.stat().st_size)
            stream.write(b'x')
            stream.flush()
        elif case.startswith('bad-') or case == 'both-bad':
            if case == 'both-bad':
                paths = [new / 'initramfs', old / 'umi.dtb']
            elif case == 'bad-record':
                paths = [target / 'current.bin']
            else:
                paths = [new / case.removeprefix('bad-')]
            for path in paths:
                stream = undo.enter_context(path.open('r+b', buffering=0))
                stream.seek(-1, 2)
                byte = stream.read(1)
                stream.seek(-1, 2)
                stream.write(bytes([byte[0] ^ 1]))
                undo.callback(stream.write, byte)
                undo.callback(stream.seek, -1, 2)
        yield


def run(sandbox, out, current=None, previous=None):
    out.mkdir(mode=0o700)
    real = current is not None
    if not real:
        current, previous = synthetic_slots(out)
    root = json.loads((current / 'boot.json').read_text())['root_uuid']
    volume = out / 'volume'
    volume.mkdir()
    target = volume / '.umi-boot'
    old = publish(previous, target, root)
    new = publish(current, target, root)
    if old == new:
        raise ValueError('need two distinct slots')
    size = 144 if not real else 768
    make_disk(out, volume, root, size, False)
    for case, expected in [('efi-success', new), ('efi-failure', new), ('manual-current', new),
                           ('manual-previous', old), ('scan-failure', None)]:
        check(sandbox, out, case, expected, root, real)
    for case in FALLBACK[:-1]:
        fsid = str(uuid.uuid4()) if case == 'wrong-root' else root
        with damaged(case, target, new, old):
            make_disk(out, volume, fsid, size, case == 'duplicate')
        check(sandbox, out, case, old if case in RECOVER else None, root, real)
    if not real:
        # A prohibited argument must fail even when the DTB digest is valid.
        dtb = current / 'umi.dtb'
        subprocess.run(['fdtput', '-ts', dtb, '/chosen', 'xiaomi,umi-bootargs', 'root=/dev/other'],
                       check=True)
        meta = json.loads((current / 'boot.json').read_text())
        meta['files']['umi.dtb'] = {'sha256': sha256(dtb.read_bytes()).hexdigest(),
                                    'size': dtb.stat().st_size}
        (current / 'boot.json').write_text(json.dumps(meta))
        publish(previous, target, root)
        publish(current, target, root)
        make_disk(out, volume, root, size, False)
        check(sandbox, out, 'bad-args', old, root, real)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sandbox', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--slots', nargs=2, type=Path, metavar=('CURRENT', 'PREVIOUS'),
                        help='test two prepared slots with a 512 MiB sandbox')
    args = parser.parse_args()
    run(args.sandbox.resolve(), args.out.resolve(), *(args.slots or ()))
