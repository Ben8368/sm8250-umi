#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the production Linux launcher with pinned UEFI headers and mock services."""
import argparse
from pathlib import Path
import platform
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
CODE = HERE.parents[2] / 'devices/xiaomi/umi/boot/edk2/overlay/LinuxFdtDiag'


def test(source, sanitize=False):
    inc = source / 'Mu_Basecore/MdePkg/Include'
    arch = {'x86_64': 'X64', 'aarch64': 'AArch64'}[platform.machine()]
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'launcher'
        command = ['cc', '-Wall', '-Werror', '-fshort-wchar', '-ffunction-sections',
                   '-Wl,--gc-sections', '-I', CODE, '-I', inc, '-I', inc / arch,
                   HERE / 'test-linux-boot.c', '-lfdt', '-o', exe]
        if sanitize:
            command[1:1] = ['-fsanitize=address,undefined', '-fno-omit-frame-pointer']
        subprocess.run(command, check=True)
        for scenario in ('return-success', 'return-error', 'return-oom', 'pre-entry-oom',
                         'reused-handle', 'no-images', 'audit-failure', 'publish-failure',
                         'quiesce-success', 'quiesce-failure',
                         'restore-failure', 'provider-failure', 'lookup-failure',
                         'identity-failure', 'unload-failure', 'tree-validation'):
            subprocess.run([exe, scenario], check=True, timeout=10)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware_source', type=Path)
    parser.add_argument('--sanitize', action='store_true')
    args = parser.parse_args()
    test(args.firmware_source, args.sanitize)
