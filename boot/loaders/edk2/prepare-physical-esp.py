#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Register the opt-in Umi physical storage probe in the firmware volume."""
import shutil


def prepare(target, dsc, fdf, replace_once, gpt_ram=False):
    app = "umiLinuxPkg/Application/LinuxFdtDiag/UmiPhysicalEspBoot.inf"
    library = target / "Library/UmiPhysicalBootOptionsLib"
    library.mkdir()
    source = target / "Application/LinuxFdtDiag"
    for name in ("UmiPhysicalBootOptionsLib.c", "UmiPhysicalBootOptionsLib.inf"):
        shutil.copy2(source / name, library / name)
    if gpt_ram:
        replace_once(library / "UmiPhysicalBootOptionsLib.c", 'L"Umi fnOS (UFS)"',
                     'L"Umi UFS GPT probe (RAM)"')

    replace_once(
        dsc,
        "SiliciumNullPkg/Library/PlatformBootOptionsLibNull/PlatformBootOptionsLibNull.inf",
        "umiLinuxPkg/Library/UmiPhysicalBootOptionsLib/UmiPhysicalBootOptionsLib.inf",
    )
    replace_once(
        fdf,
        "INF MdeModulePkg/Application/BootManagerMenuApp/BootManagerMenuApp.inf",
        f"INF MdeModulePkg/Application/BootManagerMenuApp/BootManagerMenuApp.inf\n  INF {app}",
    )
    with dsc.open("a", encoding="utf-8", newline="") as stream:
        stream.write(f"\n[Components]\n  {app} {{\n"
                     "    <LibraryClasses>\n"
                     "      DebugLib|MdePkg/Library/BaseDebugLibSerialPort/BaseDebugLibSerialPort.inf\n"
                     "  }\n")
