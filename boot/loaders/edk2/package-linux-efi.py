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
NATIVE = runpy.run_path(str(HERE / 'fnos-efi-payload.py'))
CAPABILITY = runpy.run_path(str(HERE / 'physical-esp-capability.py'))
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


def payloads(stage, build, virt, kernel_evidence=None, busybox_deb=None, runtime_reset=False, runtime_warm=False,
             runtime_shutdown=False, native_inputs=None, esp_uuid=None, *, umi_wrapper=False):
    name = 'VirtLinuxBoot' if virt else 'UmiLinuxBoot'
    marker = ('VIRT_EFI_RAM2 QEMU test only' if virt else 'UMI_EFI_RAM2 checking Umi RAM device')
    fv_launcher = False
    if runtime_reset:
        manifest = json.loads(GENERIC['recorded_file'](build, 'overlay-manifest.json'))
        if manifest.get('runtime_reset') is not True:
            raise ValueError('expected the EFI runtime reset firmware build')
        if manifest.get('runtime_warm', False) != runtime_warm:
            raise ValueError('firmware build has a different runtime reset action')
        if manifest.get('runtime_shutdown', False) != runtime_shutdown:
            raise ValueError('firmware build has a different runtime shutdown action')
        expected_native = native_inputs[1:] if native_inputs else (None, None)
        if (manifest.get('fnos_boot_sha256'), manifest.get('fnos_root_uuid')) != expected_native:
            raise ValueError('firmware build has different fnOS inputs')
        if manifest.get('fnos_esp_uuid') != esp_uuid:
            raise ValueError('firmware build has a different ESP selector')
        fv_launcher = (not virt and native_inputs is not None and
                       manifest.get('umi_ufs_handoff_identity') is True)
        if not virt and esp_uuid:
            if not fv_launcher:
                raise ValueError('a physical ESP requires the Umi UFS handoff firmware build')
            CAPABILITY['verify'](build, GENERIC['recorded_file'])
        if fv_launcher:
            name = 'UmiPhysicalEspBoot'
            marker = 'Umi physical ESP selected' if esp_uuid else 'Umi UFS GPT verified; DMA stopped'
        filename = f'AARCH64/{name}.efi'
        app = GENERIC['recorded_file'](build, filename)
    else:
        app = (build / f'AARCH64/{name}.efi').read_bytes()
    pe, = struct.unpack_from('<I', app, 60)
    if (app[:2] != b'MZ' or pe + 94 > len(app) or app[pe:pe+6] != b'PE\0\0\x64\xaa' or
            struct.unpack_from('<H', app, pe + 24 + 68)[0] != 10 or marker.encode('utf-16le') not in app):
        raise ValueError(f'expected the {name} AArch64 EFI application')
    files = {} if fv_launcher else {'EFI/BOOT/BOOTAA64.EFI': app}
    if native_inputs:
        image, initrd, _ = NATIVE['payload'](*native_inputs)
        if GENERIC['payload_id'](image, initrd).encode('utf-16le') not in app:
            raise ValueError('launcher was built for different native payload bytes')
        if umi_wrapper and esp_uuid:
            # The firmware-volume launcher must find both files on the UFS ESP.
            return {}
        return {**files, 'LINUX.EFI': image, 'INITRD.GZ': initrd}
    if kernel_evidence:
        image, initrd = GENERIC['generic_payload'](kernel_evidence, busybox_deb, runtime_reset, runtime_warm,
                                                  runtime_shutdown)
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
    if 'EFI/BOOT/BOOTAA64.EFI' in files:
        subprocess.run(['mmd', '-i', path, '::/EFI', '::/EFI/BOOT'], check=True)
    for filename, data in files.items():
        subprocess.run(['mcopy', '-i', path, '-', '::/' + filename], input=data, check=True)
    return path.read_bytes()


def verify_fat(path, files, *, expected_size=FAT_BYTES):
    if path.stat().st_size != expected_size:
        raise ValueError('wrong FAT size')
    subprocess.run(['fsck.fat', '-n', path], check=True)
    if 'EFI/BOOT/BOOTAA64.EFI' not in files:
        roots = subprocess.check_output(['mdir', '-a', '-b', '-i', path, '::/'], text=True).splitlines()
        if sorted(roots) != sorted('::/' + name for name in files):
            raise ValueError('unexpected files or directories in firmware-volume launcher FAT')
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
    parser.add_argument('--runtime-shutdown', action='store_true', help='use the shutdown probe')
    parser.add_argument('--fnos-boot', type=Path, help='native fnOS Android boot image')
    parser.add_argument('--fnos-boot-sha256', help='expected native boot image SHA-256')
    parser.add_argument('--fnos-root-uuid', help='UUID of the intended Btrfs root')
    parser.add_argument('--fnos-esp-uuid', help='GPT partition UUID embedded in the launcher')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--umi', type=Path, help='v4 recorder for an Android RAM-only wrapper')
    mode.add_argument('--virt', action='store_true', help='QEMU-only FAT, no Android wrapper')
    parser.add_argument('--verify-only', action='store_true')
    args = parser.parse_args()
    native_inputs = (args.fnos_boot, args.fnos_boot_sha256, args.fnos_root_uuid)
    if any(native_inputs) and not all(native_inputs):
        parser.error('all three fnOS inputs are required')
    if args.fnos_esp_uuid and not args.fnos_boot:
        parser.error('--fnos-esp-uuid requires fnOS inputs')
    if args.fnos_boot and (args.stage or args.kernel_evidence or args.busybox_deb or not args.runtime_reset
                           or args.runtime_warm or args.runtime_shutdown):
        parser.error('fnOS requires runtime reset and excludes other payloads')
    if args.stage:
        if args.kernel_evidence or args.busybox_deb:
            parser.error('use either the archival stage FAT or the generic kernel and BusyBox inputs')
    elif not args.fnos_boot and (not args.kernel_evidence or not args.busybox_deb):
        parser.error('without an archival stage FAT, --kernel-evidence and --busybox-deb are required')
    if args.runtime_reset and not (args.kernel_evidence or args.fnos_boot):
        parser.error('--runtime-reset requires generic kernel or fnOS inputs')
    if args.runtime_warm and not args.runtime_reset:
        parser.error('--runtime-warm requires --runtime-reset')
    if args.runtime_shutdown and (not args.runtime_reset or args.runtime_warm):
        parser.error('--runtime-shutdown requires --runtime-reset and excludes --runtime-warm')
    files = payloads(args.stage, args.build, args.virt, args.kernel_evidence, args.busybox_deb,
                     args.runtime_reset, args.runtime_warm, args.runtime_shutdown,
                     native_inputs if args.fnos_boot else None, args.fnos_esp_uuid,
                     umi_wrapper=args.umi is not None)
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
