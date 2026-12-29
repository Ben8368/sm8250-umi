# SPDX-License-Identifier: GPL-2.0-only
"""One-shot Umi boot requests. Only Linux promotes a healthy, exact slot."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import runpy
import struct
import subprocess

HERE = Path(__file__).resolve().parent
SLOTS = runpy.run_path(str(HERE.parents[2] / 'boot/loaders/u-boot/publish-slot.py'))
PAGE = 0xb03fe000
REG = struct.pack('>IIII', 0, PAGE, 0, 4096)
NODE = '/reserved-memory/umi-trial@b03fe000'
RAMOOPS = '/reserved-memory/ramoops@b0000000'


class TrialArmError(RuntimeError):
    def __init__(self, message, *, written):
        super().__init__(message)
        self.written = written


def reserve_page(dtb):
    """Shrink only the known unused pmsg allocation. Never overlap ramoops."""
    def get(node, name):
        raw = subprocess.check_output(['fdtget', '-tx', dtb, node, name], text=True)
        return tuple(int(word, 16) for word in raw.split())

    def put(node, name, *cells):
        subprocess.run(['fdtput', '-tx', dtb, node, name, *(f'{x:x}' for x in cells)],
                       check=True)

    reg = get(RAMOOPS, 'reg')
    if get(RAMOOPS, 'record-size') != (0,) or get(RAMOOPS, 'console-size') != (0x200000,):
        raise ValueError('unknown ramoops layout')
    if reg == (0, 0xb0000000, 0, 0x400000) and get(RAMOOPS, 'pmsg-size') == (0x200000,):
        put(RAMOOPS, 'reg', 0, 0xb0000000, 0, 0x300000)
        put(RAMOOPS, 'pmsg-size', 0x100000)
        subprocess.run(['fdtput', '-c', dtb, NODE], check=True)
        put(NODE, 'reg', 0, PAGE, 0, 4096)
        subprocess.run(['fdtput', dtb, NODE, 'no-map'], check=True)
        # Keep the rest of the original carveout reserved too.
        for address, length in ((0xb0300000, 0xfe000), (0xb03ff000, 0x1000)):
            node = f'/reserved-memory/umi-spare@{address:x}'
            subprocess.run(['fdtput', '-c', dtb, node], check=True)
            put(node, 'reg', 0, address, 0, length)
            subprocess.run(['fdtput', dtb, node, 'no-map'], check=True)
    subprocess.run(['fdtput', '-t', 's', dtb, NODE, 'compatible',
                    'xiaomi,umi-trial'], check=True)
    compatible = subprocess.check_output(
        ['fdtget', '-t', 's', dtb, NODE, 'compatible'], text=True).strip()
    if (get(RAMOOPS, 'reg') != (0, 0xb0000000, 0, 0x300000)
            or get(RAMOOPS, 'pmsg-size') != (0x100000,)
            or get(NODE, 'reg') != (0, PAGE, 0, 4096) or get(NODE, 'no-map')
            or compatible != 'xiaomi,umi-trial'):
        raise ValueError('no dedicated warm reset page')


def release_name(name):
    if not re.fullmatch(r'[0-9][0-9A-Za-z.+_-]{0,110}-trim', name):
        raise ValueError('invalid release')
    return name


def boot_parameters(text):
    result = {}
    for entry in text.split():
        key, _, value = entry.partition('=')
        if key in ('umi.policy', 'umi.slot', 'umi.trial', 'umi.bootargs', 'umi.request'):
            if key in result:
                raise ValueError('duplicate boot parameter')
            result[key] = value
    if (result.get('umi.policy') != 'trial1'
            or not re.fullmatch('[a-f0-9]{64}', result.get('umi.slot', ''))
            or result.get('umi.trial', result['umi.slot']) != result['umi.slot']):
        raise ValueError('not booted by the trial firmware')
    return result


@contextmanager
def locked(directory):
    import fcntl
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def read_slot(directory, root, name):
    path = directory / (name + '.bin')
    if path.is_symlink():
        raise ValueError('unexpected manifest link')
    data = path.read_bytes()
    slot = SLOTS['manifest_slot'](data, directory / 'kernels', root, name)
    meta = json.loads((slot / 'boot.json').read_text())
    return data, meta.get('release')


def request_bytes(manifest, replicated=False):
    if len(manifest) < 32:
        raise ValueError('invalid trial manifest')
    return (b'UMITRY02' if replicated else b'UMITRY01') + manifest[-32:]


def arm(data):
    node = Path('/sys/firmware/devicetree/base' + NODE)
    if ((node / 'reg').read_bytes() != REG or (node / 'no-map').read_bytes() != b''
            or os.sysconf('SC_PAGE_SIZE') != 4096):
        raise TrialArmError('wrong running DTB or page size', written=False)
    try:
        fd = os.open('/dev/umi-trial-request', os.O_WRONLY | os.O_CLOEXEC)
    except OSError as error:
        raise TrialArmError(str(error), written=False) from error
    try:
        request = request_bytes(data, 'umi.request=2' in Path('/proc/cmdline').read_text().split())
        try:
            if os.write(fd, request) != len(request):
                raise TrialArmError('short trial request write', written=True)
        except TrialArmError:
            raise
        except OSError as error:
            raise TrialArmError(str(error), written=True) from error
    finally:
        os.close(fd)
    try:
        fd = os.open('/dev/umi-trial-request', os.O_RDONLY | os.O_CLOEXEC)
    except OSError as error:
        raise TrialArmError(str(error), written=True) from error
    try:
        try:
            if os.read(fd, len(request)) != request:
                raise TrialArmError('trial request readback mismatch', written=True)
        except TrialArmError:
            raise
        except OSError as error:
            raise TrialArmError(str(error), written=True) from error
    finally:
        os.close(fd)


def finish(directory, root, params, running, healthy):
    """Power loss between writes leaves current bootable and previous intact."""
    with locked(directory):
        SLOTS['recover_pending'](directory, directory / 'kernels', root)
        previous_path = directory / 'previous.bin'
        path = directory / 'trial.bin'
        if path.is_symlink() or not path.is_file():
            raise ValueError('unexpected trial manifest')
        try:
            current, current_release = read_slot(directory, root, 'current')
        except (FileNotFoundError, ValueError):
            if 'umi.trial' in params:
                raise
            previous, previous_release = read_slot(directory, root, 'previous')
            if params['umi.slot'] != previous[-32:].hex() or running != previous_release:
                raise ValueError('recovery boot is not the verified previous slot') from None
            # Keep previous intact and don't copy an invalid manifest back to it.
            SLOTS['replace'](directory / 'current.bin', previous)
            os.replace(path, directory / 'rolled-back.bin')
            SLOTS['sync_dir'](directory)
            return 'rolled-back'
        if 'umi.trial' not in params:
            if params['umi.slot'] == current[-32:].hex() and running == current_release:
                action = 'confirmed' if current == path.read_bytes() else 'rolled-back'
            elif previous_path.is_file():
                previous, previous_release = read_slot(directory, root, 'previous')
                if (params['umi.slot'] != previous[-32:].hex() or
                        running != previous_release):
                    raise ValueError('recovery boot is not a recorded slot')
                SLOTS['replace'](directory / 'pending.bin', current)
                SLOTS['replace'](directory / 'current.bin', previous)
                SLOTS['replace'](previous_path, current)
                (directory / 'pending.bin').unlink()
                SLOTS['sync_dir'](directory)
                action = 'rolled-back'
            else:
                raise ValueError('recovery boot is not a recorded slot')
        else:
            candidate, new = read_slot(directory, root, 'trial')
            if (candidate[-32:].hex() != params['umi.trial'] or new != running
                    or not healthy):
                raise ValueError('trial not healthy or identity mismatch')
            if current != candidate:
                if current_release == new:
                    raise ValueError('shared release would overwrite rollback modules')
                SLOTS['replace'](directory / 'pending.bin', current)
                SLOTS['replace'](directory / 'current.bin', candidate)
                SLOTS['replace'](directory / 'previous.bin', current)
                (directory / 'pending.bin').unlink()
                SLOTS['sync_dir'](directory)
            action = 'confirmed'
        os.replace(path, directory / (action + '.bin'))
        SLOTS['sync_dir'](directory)
        return action
