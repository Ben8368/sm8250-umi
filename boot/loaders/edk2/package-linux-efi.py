#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build a private, temporary Umi Linux EFI probe or a separate virt FAT fixture."""
import argparse
import gzip
from hashlib import sha1, sha256
import json
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
TOOLS = runpy.run_path(str(HERE / 'package-ram-experiment.py'))
INPUTS = runpy.run_path(str(HERE / 'capture-linux-efi-qemu.py'))['INPUTS']
GENERIC = runpy.run_path(str(HERE / 'linux-efi-payload.py'))
CONTROL = 'b1f8e87a220edf8fadd022c57068c439653f041f42ef551517dc136ac462c288'
PROBE_SHA = '7142ca0a7a67e0072f5075d828d56d604aeac76744b8ef1e31716a26f8222632'
FAT_BYTES = GENERIC['FAT_BYTES']
LAYOUT = TOOLS['Layout']('linux-efi-ram2', 2, 4096, 0, 0x6100000)


def efi_initrd(initrd):
    reader = runpy.run_path(str(HERE / 'package-fdt-reader.py'))
    script = reader['probe_script'](initrd)
    entry = runpy.run_path(str(reader['ABL'] / 'make-ram-probe.py'))['newc_entry']
    marker = b'\nsetup_acm &'
    if script.count(marker) != 1:
        raise ValueError('missing probe setup')
    script = script.replace(marker, b'\n' + (HERE / 'efi-probe.sh').read_bytes() + marker)
    # Linux accepts a sequence of aligned compressed and plain newc archives.
    # Leave the pinned original bytes untouched, add a distinct EFI-only PID 1.
    return (initrd + bytes(-len(initrd) % 4) + entry('umi-efi', 1, 0o100755, script)
            + entry('TRAILER!!!', 0, 0, b''))


def payloads(stage, build, virt, kernel_evidence=None, busybox_deb=None, runtime_reset=False, runtime_warm=False):
    name = 'VirtLinuxBoot' if virt else 'UmiLinuxBoot'
    filename = f'AARCH64/{name}.efi'
    if runtime_reset:
        manifest = json.loads(GENERIC['recorded_file'](build, 'overlay-manifest.json'))
        if manifest.get('runtime_reset') is not True:
            raise ValueError('expected the EFI runtime reset firmware build')
        if manifest.get('runtime_warm', False) != runtime_warm:
            raise ValueError('firmware build has a different runtime reset action')
        app = GENERIC['recorded_file'](build, filename)
    else:
        app = (build / filename).read_bytes()
    marker = ('VIRT_EFI_RAM2 QEMU test only' if virt else 'UMI_EFI_RAM2 checking Umi RAM device')
    pe, = struct.unpack_from('<I', app, 60)
    if (app[:2] != b'MZ' or pe + 94 > len(app) or app[pe:pe+6] != b'PE\0\0\x64\xaa' or
            struct.unpack_from('<H', app, pe + 24 + 68)[0] != 10 or marker.encode('utf-16le') not in app):
        raise ValueError(f'expected the {name} AArch64 EFI application')
    files = {'EFI/BOOT/BOOTAA64.EFI': app}
    if kernel_evidence:
        image, initrd = GENERIC['generic_payload'](kernel_evidence, busybox_deb, runtime_reset, runtime_warm)
        identity = GENERIC['payload_id'](image, initrd)
        if identity.encode('utf-16le') not in app:
            raise ValueError('launcher was built for different kernel or initramfs bytes')
        return {**files, 'LINUX.EFI': image, 'INITRD.GZ': initrd}
    if 'EFI_RAM2 payload %s'.encode('utf-16le') in app:
        raise ValueError('use an archival launcher with the stage FAT')
    for filename, expected in INPUTS.items():
        data = subprocess.check_output(['mtype', '-i', stage, '::/' + filename])
        if sha256(data).hexdigest() != expected:
            raise ValueError(f'unexpected {filename} from the archival FAT')
        if filename == 'INITRD.GZ':
            data = efi_initrd(data)
            if sha256(data).hexdigest() != PROBE_SHA:
                raise ValueError('EFI probe changed, review the archive and launcher together')
        files[filename] = data
    return files


def make_fat(path, files):
    with path.open('xb') as stream:
        stream.truncate(FAT_BYTES)
    subprocess.run(['mkfs.fat', '--invariant', '-F', '16', '-n', 'UMIEFI2', path], check=True)
    subprocess.run(['mmd', '-i', path, '::/EFI', '::/EFI/BOOT'], check=True)
    for filename, data in files.items():
        subprocess.run(['mcopy', '-i', path, '-', '::/' + filename], input=data, check=True)
    return path.read_bytes()


def verify_fat(path, files):
    if path.stat().st_size != FAT_BYTES:
        raise ValueError('wrong RAM FAT size')
    subprocess.run(['fsck.fat', '-n', path], check=True)
    for filename, expected in files.items():
        data = subprocess.check_output(['mtype', '-i', path, '::/' + filename])
        if data != expected:
            raise ValueError(f'RAM FAT readback mismatch for {filename}')
        print(sha256(data).hexdigest(), filename)


def wrap(control, fat, runtime_fd=None):
    base = control.read_bytes()
    if sha256(base).hexdigest() != CONTROL:
        raise ValueError('expected the handset-tested v4 recorder')
    kernel, old, dtb = runpy.run_path(str(HERE / 'package-dtb-control.py'))['sections'](base)
    payload = gzip.decompress(kernel)
    verify = TOOLS['verify_image']
    verify(base, TOOLS['ABL_CONTROL'], payload, dtb, old)
    if len(fat) != FAT_BYTES:
        raise ValueError('expected 80 MiB RAM FAT')
    if runtime_fd is not None:
        shim = payload[:-TOOLS['FD_SIZE']]
        TOOLS['check_shim_fd'](shim, runtime_fd)
        payload = shim + runtime_fd
        kernel = gzip.compress(payload, mtime=0)
    header = bytearray(base[:4096])
    struct.pack_into('<I', header, 8, len(kernel))
    struct.pack_into('<I', header, 16, len(fat))
    struct.pack_into('<Q', header, 1652, LAYOUT.dtb_offset)
    digest = sha1()
    for section in (kernel, fat, b'', b'', dtb):
        digest.update(section)
        digest.update(struct.pack('<I', len(section)))
    header[576:608] = digest.digest().ljust(32, b'\0')
    image = bytes(header) + b''.join(s + bytes(-len(s) % 4096) for s in (kernel, fat, dtb))
    print(verify(image, LAYOUT, payload, dtb, fat))
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', type=Path, nargs='?', help='archival stage FAT for RAM2 replay')
    parser.add_argument('build', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--kernel-evidence', type=Path)
    parser.add_argument('--busybox-deb', type=Path)
    parser.add_argument('--runtime-reset', action='store_true', help='use the matching EFI runtime firmware build')
    parser.add_argument('--runtime-warm', action='store_true', help='use the warm reset probe')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--umi', type=Path, help='v4 recorder for an Android RAM-only wrapper')
    mode.add_argument('--virt', action='store_true', help='QEMU-only FAT, no Android wrapper')
    parser.add_argument('--verify-only', action='store_true')
    args = parser.parse_args()
    if args.stage:
        if args.kernel_evidence or args.busybox_deb:
            parser.error('use either the archival stage FAT or the generic kernel and BusyBox inputs')
    elif not args.kernel_evidence or not args.busybox_deb:
        parser.error('without an archival stage FAT, --kernel-evidence and --busybox-deb are required')
    if args.runtime_reset and not args.kernel_evidence:
        parser.error('--runtime-reset requires the generic kernel inputs')
    if args.runtime_warm and not args.runtime_reset:
        parser.error('--runtime-warm requires --runtime-reset')
    files = payloads(args.stage, args.build, args.virt, args.kernel_evidence, args.busybox_deb,
                     args.runtime_reset, args.runtime_warm)
    runtime_fd = (GENERIC['recorded_file'](args.build, 'SILICIUM_UEFI.fd')
                  if args.runtime_reset and args.umi else None)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'boot.fat'
        if args.verify_only:
            image = args.output.read_bytes()
            if args.umi:
                sections = runpy.run_path(str(HERE / 'package-dtb-control.py'))['sections']
                fat = sections(image)[1]
                if wrap(args.umi, fat, runtime_fd) != image:
                    raise ValueError('unexpected wrapper changes')
            else:
                fat = image
            path.write_bytes(fat)
        else:
            fat = make_fat(path, files)
            image = wrap(args.umi, fat, runtime_fd) if args.umi else fat
        verify_fat(path, files)
        if not args.verify_only:
            with args.output.open('xb') as out:
                out.write(image)
        print(sha256(image).hexdigest(), args.output)


if __name__ == '__main__':
    main()
