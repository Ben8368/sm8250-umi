#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Bind the Umi reset adaptation to the Linux profile's runtime DXE driver."""
import shutil
import subprocess


INCLUDES = (
    'Silicon/Qualcomm/KonaPkg/KonaPkg.dsc.inc',
    'Silicon/Qualcomm/QcomPkg/QcomPkg.dsc.inc',
    'Silicon/Silicium/SiliciumPkg/SiliciumPkg.dsc.inc',
)
RESET_DRIVER = 'MdeModulePkg/Universal/ResetSystemRuntimeDxe/ResetSystemRuntimeDxe.inf'
LIBRARY = 'UmiRuntimeResetLib'


def prepare(source, target, overlay, dsc, replace_once):
    library = target / 'Library' / LIBRARY
    shutil.copytree(overlay, library, ignore=shutil.ignore_patterns('pinned-reset.patch'))
    for component in ('UmiResetSystem', 'UmiSpmi'):
        relative = f'Platforms/Xiaomi/umiPkg/Library/{component}Lib/{component}.c'
        original = subprocess.check_output(['git', '-C', source, 'show', f'HEAD:{relative}'])
        (library / f'{component}.c').write_bytes(original)
    subprocess.run(['patch', '--batch', '--forward', '--fuzz=0', '-p1', '-i',
                    overlay / 'pinned-reset.patch'], cwd=library, check=True)

    # Copy the shared include chain into the generated package. The other
    # drivers and the upstream board package keep their existing bindings.
    parent = dsc
    for relative in INCLUDES:
        previous = '/'.join(relative.split('/')[-2:])
        local = target / 'Include' / relative.split('/')[-1]
        shutil.copyfile(source / relative, local)
        replace_once(parent, f'!include {previous}', f'!include umiLinuxPkg/Include/{local.name}')
        parent = local
    # The upstream global entries point to ResetSystemLib providers, which do
    # not implement HwResetSystemLib. The runtime driver below supplies the
    # matching UmiRuntimeResetLib explicitly.
    replace_once(dsc, '  HwResetSystemLib|umiLinuxPkg/Library/UmiResetSystemLib/UmiResetSystemLib.inf\n', '')
    replace_once(parent, '  HwResetSystemLib|ArmPkg/Library/ArmPsciResetSystemLib/ArmPsciResetSystemLib.inf\n', '')
    replace_once(parent, f'  {RESET_DRIVER}\n',
                 f'  {RESET_DRIVER} {{\n'
                 '    <LibraryClasses>\n'
                 f'      HwResetSystemLib|umiLinuxPkg/Library/{LIBRARY}/{LIBRARY}.inf\n'
                 '      DebugLib|MdePkg/Library/BaseDebugLibNull/BaseDebugLibNull.inf\n'
                 '      ReportStatusCodeLib|MdePkg/Library/BaseReportStatusCodeLibNull/BaseReportStatusCodeLibNull.inf\n'
                 '  }\n')
