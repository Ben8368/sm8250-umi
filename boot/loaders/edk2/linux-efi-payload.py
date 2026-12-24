#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare a verified generic CSOT kernel and its standalone RAM probe."""
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import runpy
import struct
import subprocess
import tempfile
from zlib import crc32

HERE = Path(__file__).resolve().parent
ABL = HERE.parents[2] / 'devices/xiaomi/umi/boot/abl/tools'
FAT_BYTES = 80 * 1024**2


def recorded_file(root, name):
    matches = [line.split()[0] for line in (root / 'SHA256SUMS').read_text().splitlines()
               if re.fullmatch(rf'[0-9a-f]{{64}}  (?:\./)?{re.escape(name)}', line)]
    data = (root / name).read_bytes()
    if matches != [sha256(data).hexdigest()]:
        raise ValueError(f'missing or mismatched build digest: {root / name}')
    return data


def linux_image(data):
    if len(data) < 64:
        raise ValueError('truncated ARM64 Image')
    pe, = struct.unpack_from('<I', data, 60)
    if (data[:2] != b'MZ' or data[56:60] != b'ARMd' or pe + 94 > len(data)
            or data[pe:pe+6] != b'PE\0\0\x64\xaa'
            or data[pe+24:pe+26] != b'\x0b\x02' or data[pe+92:pe+94] != b'\x0a\0'):
        raise ValueError('expected an AArch64 Linux EFI stub Image')


def warm_restart_script(script):
    old = (b"    log 'restart deadline reached; rebooting to the installed system'\n"
           b"    reboot -f -n\n"
           b"    log 'reboot returned; trying sysrq-trigger'\n"
           b"    printf 'b\\n' >/proc/sysrq-trigger")
    new = (b"    if request_warm_reset; then\n"
           b"        reboot -f -n\n"
           b"        log 'EFI_RUNTIME warm reboot returned'\n"
           b"    fi")
    if script.count(old) != 1:
        raise ValueError('unexpected RAM probe restart block')
    # The restart timer runs in a subshell, so define the function first.
    timer = b'# Independent of configfs, serial logging and root device presence.'
    if script.count(timer) != 1:
        raise ValueError('unexpected RAM probe timer')
    warm = (HERE / 'efi-runtime-warm.sh').read_bytes()
    return script.replace(old, new).replace(timer, warm + b'\n' + timer)


def shutdown_script(script):
    old = (b"    log 'restart deadline reached; rebooting to the installed system'\n"
           b"    reboot -f -n\n"
           b"    log 'reboot returned; trying sysrq-trigger'\n"
           b"    printf 'b\\n' >/proc/sysrq-trigger")
    timer = b'# Independent of configfs, serial logging and root device presence.'
    if script.count(old) != 1 or script.count(timer) != 1:
        raise ValueError('unexpected RAM probe shutdown block')
    new = (b"    if request_efi_shutdown; then\n"
           b"        poweroff -f -n\n"
           b"        log 'EFI_SHUTDOWN poweroff returned'\n"
           b"    fi")
    helper = (HERE / 'efi-runtime-shutdown.sh').read_bytes()
    return script.replace(old, new).replace(timer, helper + b'\n' + timer)


def pinned_busybox(deb):
    lock = json.loads((HERE / 'source-lock.json').read_text())['generic_probe_busybox']
    if sha256(deb.read_bytes()).hexdigest() != lock['sha256']:
        raise ValueError('expected the pinned Ubuntu ARM64 busybox-static .deb')
    with tempfile.TemporaryDirectory() as directory:
        subprocess.run(['dpkg-deb', '-x', deb, directory], check=True)
        return (Path(directory) / 'usr/bin/busybox').read_bytes()


def generic_initrd(deb, version, commit, image_sha, runtime_reset=False, runtime_warm=False,
                   runtime_shutdown=False):
    if runtime_warm and not runtime_reset:
        raise ValueError('warm reset requires the EFI runtime reset candidate')
    if runtime_shutdown and (not runtime_reset or runtime_warm):
        raise ValueError('shutdown requires runtime reset and excludes warm reset')
    busybox = pinned_busybox(deb)

    script = (ABL / 'umi-ram-probe.sh').read_bytes()
    marker = b'\nsetup_acm &'
    if script.count(marker) != 1 or script.count(b'reboot -n') != 1:
        raise ValueError('unexpected RAM probe setup or reboot command')
    probe = (HERE / 'efi-probe.sh').read_bytes() + (HERE / 'efi-memory-probe.sh').read_bytes()
    if runtime_reset:
        probe += (HERE / 'efi-runtime-probe.sh').read_bytes()
    identity = f'\nlog "EFI_KERNEL version={version} commit={commit} Image.sha256={image_sha}"\n'.encode()
    script = script.replace(marker, identity + probe + marker).replace(b'reboot -n', b'reboot -f -n')
    script = script.replace(b'*-csot-sm8250)', b'*-csot-sm8250|*-csot-generic)')
    if runtime_warm:
        script = warm_restart_script(script)
    if runtime_shutdown:
        script = shutdown_script(script)
    entry = runpy.run_path(str(ABL / 'make-ram-probe.py'))['newc_entry']
    files = [('bin', 0o40755, b''), ('bin/busybox', 0o100755, busybox),
             ('umi-efi', 0o100755, script)]
    files.extend((f'bin/{name}', 0o120777, b'busybox') for name in
                 ('sh', 'mkdir', 'mount', 'uname', 'sleep', 'reboot', 'readlink',
                  'cat', 'blkid', 'ln', 'dmesg', 'od'))
    if runtime_shutdown:
        files.append(('bin/poweroff', 0o120777, b'busybox'))
    files.append(('TRAILER!!!', 0, b''))
    compressed = BytesIO()
    with gzip.GzipFile(fileobj=compressed, mode='wb', mtime=0) as archive:
        for inode, (name, mode, data) in enumerate(files, 1):
            archive.write(entry(name, inode, mode, data))
    return compressed.getvalue()


def generic_payload(evidence, deb, runtime_reset=False, runtime_warm=False, runtime_shutdown=False):
    profile = recorded_file(evidence, 'profile')
    pin = recorded_file(evidence, 'kernel-source.tsv').decode('ascii')
    match = re.fullmatch(r'(7\.3\.(?:0|[1-9][0-9]*))\t([0-9a-f]{40})\n', pin)
    if profile != b'generic\n' or match is None:
        raise ValueError('expected 7.3.y generic CSOT build evidence')
    version, commit = match.groups()
    release = recorded_file(evidence, 'kernel/include/config/kernel.release')
    if release != f'{version}-csot-generic\n'.encode():
        raise ValueError('kernel release does not match the generic Linux source pin')
    recorded_file(evidence, 'kernel/.config')
    recorded_file(evidence, 'kernel/SHA256SUMS')
    image = recorded_file(evidence / 'kernel', 'arch/arm64/boot/Image')
    linux_image(image)
    initrd = generic_initrd(deb, version, commit, sha256(image).hexdigest(), runtime_reset, runtime_warm,
                            runtime_shutdown)
    if len(image) + len(initrd) >= FAT_BYTES:
        raise ValueError('kernel and initramfs exceed the RAM FAT capacity')
    return image, initrd


def payload_id(image, initrd):
    return sha256(sha256(image).digest() + sha256(initrd).digest()).hexdigest()


def payload_header(image, initrd, runtime_reset=False):
    efi_options = 'efi=debug tp_printk' if runtime_reset else 'efi=debug,noruntime'
    return ('// SPDX-License-Identifier: GPL-2.0-only\n'
            f'#define KERNEL_BYTES {len(image)}U\n#define KERNEL_CRC 0x{crc32(image):08X}U\n'
            f'#define INITRD_BYTES {len(initrd)}U\n#define INITRD_CRC 0x{crc32(initrd):08X}U\n'
            f'#define PAYLOAD_ID L"{payload_id(image, initrd)}"\n'
            f'#define EFI_MODE L"{efi_options} log_buf_len=1M"\n'
            '#define VIRT_CONSOLE L"console=ttyAMA0 console=tty0"\n')
