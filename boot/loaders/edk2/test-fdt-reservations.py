#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run the production FDT scanner with real DTBs and synthetic EFI descriptors."""
import argparse
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
CODE = HERE.parents[2] / 'devices/xiaomi/umi/boot/edk2/overlay/LinuxFdtDiag'

DTS = """
/dts-v1/;
/memreserve/ 0xb0000000 0x400000;
/ {
    #address-cells = <2>;
    #size-cells = <2>;
    memory@80000000 { device_type = "memory"; reg = <0 0x80000000 1 0>; };
    reserved-memory {
        #address-cells = <2>;
        #size-cells = <2>;
        ranges;
        ipc@805d0000 { reg = <0 0x805d0000 0 0x20000>; no-map; };
        boot@80700000 { reg = <0 0x80700000 0 0x100000>; no-map; };
        dfps@9e300000 { reg = <0 0x9e300000 0 0x100000>; };
        pool@100000000 { reg = <1 0 0 0x1000>, <1 0x1000 0 0x1000>; reusable; };
        cma@100002000 { reg = <1 0x2000 0 0x1000>; reusable; linux,cma-default; };
        fastrpc {
            compatible = "shared-dma-pool";
            size = <0 0x2000000>;
            alignment = <0 0x400000>;
            alloc-ranges = <0 0 0 0xffffffff>;
            reusable;
        };
        skip { status = "disabled"; };
    };
};
"""


def test(source, wrapper_dtb=None):
    inc = source / 'Mu_Basecore/MdePkg/Include'
    arch = {'x86_64': 'X64', 'aarch64': 'AArch64'}[platform.machine()]
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        exe, blob = work / 'audit', work / 'input.dtb'
        harness = Path(__file__).with_suffix('.c')
        subprocess.run(['cc', '-Wall', '-Werror', '-fshort-wchar', '-ffunction-sections', '-Wl,--gc-sections',
                        '-I', source / 'Platforms/Xiaomi/umiLinuxPkg/Library/MemoryMapLib',
                        '-I', source / 'Silicon/Silicium/SiliciumPkg/Include',
                        '-I', source / 'Mu_Basecore/ArmPkg/Include',
                        '-I', source / 'Platforms/Xiaomi/umiLinuxPkg/Application/LinuxFdtDiag',
                        '-I', CODE, '-I', inc, '-I', inc / arch, harness, CODE / 'RelayBoard.c',
                        '-lfdt', '-o', exe], check=True)
        def run_fixture(before, after, expected=None):
            assert before in DTS
            subprocess.run(['dtc', '-q', '-I', 'dts', '-O', 'dtb', '-o', blob],
                           input=DTS.replace(before, after, 1), text=True, check=True)
            args = [exe, blob]
            if expected:
                args.append(expected)
            subprocess.run(args, check=True, timeout=5)

        run_fixture('', '')
        for before, after in (
            ('no-map;', 'no-map; reusable;'),
            ('no-map;', 'no-map = <1>;'),
            ('size = <0 0x2000000>;', ''),
            ('size = <0 0x2000000>;', 'size = <0 0>;'),
            ('0 0x9e300000 0 0x100000', '0xffffffff 0xfffff000 0 0x2000'),
        ):
            run_fixture(before, after, 'invalid')
        for before, after in (
            ('fastrpc {', 'another-pool {'),
            ('shared-dma-pool', 'unrelated-pool'),
            ('0x2000000>;', '0x1000000>;'),
            ('alignment = <0 0x400000>;', ''),
            ('alignment = <0 0x400000>;', 'alignment = <0x400000>;'),
            ('alignment = <0 0x400000>;', 'alignment = <0 0>;'),
            ('alignment = <0 0x400000>;', 'alignment = <0 0x300000>;'),
            ('alloc-ranges = <0 0 0 0xffffffff>;', ''),
            ('0 0 0 0xffffffff', '0 0 0'),
            ('0 0 0 0xffffffff', '0 0 0 0xffffffff 1 0 0 0x2000000'),
            ('0 0 0 0xffffffff', '0 0 1 0'),
            ('0 0 0 0xffffffff', '0xffffffff 0xffffffff 0 1'),
            ('            reusable;', '            linux,cma-default; reusable;'),
            ('            reusable;', ''),
        ):
            run_fixture(before, after, 'constraints')
        run_fixture('fastrpc {', 'fastrpc { status = "disabled";', 'missing')
        run_fixture('fastrpc {', 'other { size = <0 4096>; }; fastrpc {', 'multiple')
        for before, after in (
            ('0x9e300000 0 0x100000', '0xc1ffffff 0 1'),
            ('0xb0000000 0x400000', '0xc0000000 1'),
            ('0x80000000 1 0', '0x80000000 0 0x41ffffff'),
            ('0x80000000 1 0', '0xc0000000 0 0x1000000>, <0 0xc1000000 0 0x1000000'),
        ):
            run_fixture(before, after, 'blocked')

        # Both inputs have a zero-sized RAM placeholder. The generated profile
        # also lacks the two reservations present in the tested wrapper.
        static = source / 'Resources/DTBs/umiLinux.dtb'
        subprocess.run([exe, static, 'invalid'], check=True, timeout=5)

        def fill_banks():
            subprocess.run(['fdtput', '-t', 'x', blob, '/memory@80000000', 'reg',
                            '0', '80000000', '0', '3bb00000', '1', '80000000', '1', '0',
                            '0', 'c0000000', '0', 'c0000000'], check=True)

        shutil.copyfile(static, blob)
        fill_banks()
        for name, address, size, nomap in (
            ('ramoops@b0000000', 'b0000000', '400000', True),
            ('dfps-data@9e300000', '9e300000', '100000', False),
        ):
            node = '/reserved-memory/' + name
            subprocess.run(['fdtput', '-p', '-t', 'x', blob, node, 'reg', '0', address, '0', size], check=True)
            if nomap:
                subprocess.run(['fdtput', blob, node, 'no-map'], check=True)
        subprocess.run([exe, blob, 'platform'], check=True, timeout=5)
        if wrapper_dtb:
            verifier = CODE.parents[3] / 'hardware/memory_map.py'
            subprocess.run(['python3', '-B', verifier, wrapper_dtb], check=True)
            shutil.copyfile(wrapper_dtb, blob)
            fill_banks()
            subprocess.run([exe, blob, 'wrapper'], check=True, timeout=5)
            print('PASS: wrapper DTB, shared memory description and projected EDK2 reservations')
    print('PASS: fixed, reusable, CMA, dynamic, MEMRSV, malformed FDT and EFI descriptor boundaries')
    print('PASS: generated Umi table projection covers 21 fixed tuples; historical model reproduces four errors')
    print('PASS: production fastrpc scan, constraint drift, fragmentation, RAM and allocation boundaries')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware_source', type=Path)
    parser.add_argument('--wrapper-dtb', type=Path, help='also test the static DTB extracted from the RAM wrapper')
    args = parser.parse_args()
    test(args.firmware_source, args.wrapper_dtb)
