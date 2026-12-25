#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Extract a pinned native fnOS boot image for the temporary EFI launcher."""
import gzip
from hashlib import sha256
from pathlib import Path
import re
import runpy
import uuid

HERE = Path(__file__).resolve().parent
PACKER = HERE.parents[2] / 'boot/formats/android-boot-v2/pack-abl-v2.py'
TOOLS = runpy.run_path(str(HERE / 'linux-efi-payload.py'))


def payload(boot, expected_sha, root_uuid):
    if not re.fullmatch(r'[0-9a-f]{64}', expected_sha or ''):
        raise ValueError('a lowercase boot image SHA-256 is required')
    if not root_uuid or str(uuid.UUID(root_uuid)) != root_uuid:
        raise ValueError('a canonical lowercase root UUID is required')
    data = boot if isinstance(boot, bytes) else Path(boot).read_bytes()
    if sha256(data).hexdigest() != expected_sha:
        raise ValueError('native boot image SHA-256 mismatch')
    header, kernel, initrd, _ = runpy.run_path(str(PACKER))['split_boot'](data)
    if any(header[608:1632]):
        raise ValueError('extended boot command line is unsupported')
    cmdline = header[64:576].split(b'\0', 1)[0].decode('ascii')
    if not re.fullmatch(r'[a-zA-Z0-9_=,:./+ -]+', cmdline):
        raise ValueError('unsafe native boot command line')
    args = cmdline.split()
    roots = [arg for arg in args if arg.startswith('root=')]
    if (len(roots) != 1 or not re.fullmatch(r'root=UUID=[0-9a-f-]{36}', roots[0])
            or 'rootfstype=btrfs' not in args or 'rootflags=subvolid=5' not in args
            or any(arg.startswith(('rdinit=', 'init=')) for arg in args)):
        raise ValueError('expected a native Btrfs root boot command line')
    if roots[0] != f'root=UUID={root_uuid}':
        raise ValueError('requested root UUID differs from the native boot image')
    image = gzip.decompress(kernel)
    TOOLS['linux_image'](image)
    if len(image) + len(initrd) >= TOOLS['FAT_BYTES']:
        raise ValueError('native kernel and initramfs exceed the RAM FAT capacity')
    return image, initrd, ' '.join(args)


def header(image, initrd, cmdline, runtime_reset, esp_uuid=None):
    base = TOOLS['payload_header'](image, initrd, runtime_reset)
    virt = 'console=ttyAMA0 ' + ' '.join(arg for arg in cmdline.split() if not arg.startswith('console='))
    result = (base + '#define FNOS_EFI 1\n'
              + f'#define UMI_NATIVE_OPTIONS L"{cmdline}"\n'
              + f'#define VIRT_NATIVE_OPTIONS L"{virt}"\n')
    if esp_uuid is not None:
        value = uuid.UUID(esp_uuid)
        if str(value) != esp_uuid or value.int == 0:
            raise ValueError('a nonzero canonical ESP partition UUID is required')
        signature = ', '.join(f'0x{byte:02x}' for byte in value.bytes_le)
        result += f'#define FNOS_ESP 1\n#define FNOS_ESP_SIGNATURE {{ {signature} }}\n'
    return result
