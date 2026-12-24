#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compile the physical ESP path selector against pinned EDK2 headers."""
from pathlib import Path
import platform
import re
import runpy
import shutil
import subprocess
import tempfile
from uuid import UUID

HERE = Path(__file__).resolve().parent
CODE = HERE.parents[2] / "devices/xiaomi/umi/boot/edk2/overlay/LinuxFdtDiag"


def test_registration(gpt_ram):
    def replace_once(path, old, new):
        text = path.read_text(encoding="utf-8")
        assert text.count(old) == 1
        path.write_text(text.replace(old, new), encoding="utf-8")

    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        source = target / "Application/LinuxFdtDiag"
        source.mkdir(parents=True)
        (target / "Library").mkdir()
        for name in ("UmiPhysicalBootOptionsLib.c", "UmiPhysicalBootOptionsLib.inf"):
            shutil.copy2(CODE / name, source / name)
        dsc, fdf = target / "test.dsc", target / "test.fdf"
        dsc.write_text("SiliciumNullPkg/Library/PlatformBootOptionsLibNull/PlatformBootOptionsLibNull.inf")
        fdf.write_text("INF MdeModulePkg/Application/BootManagerMenuApp/BootManagerMenuApp.inf")
        runpy.run_path(str(HERE / "prepare-physical-esp.py"))["prepare"](target, dsc, fdf, replace_once, gpt_ram)
        assert "UmiPhysicalBootOptionsLib.inf" in dsc.read_text()
        assert "UmiPhysicalEspBoot.inf" in fdf.read_text()
        expected = 'Umi UFS GPT probe (RAM)' if gpt_ram else 'Umi fnOS (UFS)'
        assert f'L"{expected}"' in (target / 'Library/UmiPhysicalBootOptionsLib/UmiPhysicalBootOptionsLib.c').read_text()

    inf = (CODE / "UmiPhysicalEspBoot.inf").read_text()
    guid = re.search(r"FILE_GUID\s*=\s*([0-9A-Fa-f-]+)", inf).group(1)
    initializer = (CODE / "UmiPhysicalBootOptionsLib.c").read_text().split("mPhysicalEspBootGuid = {", 1)[1]
    values = [int(value, 16) for value in re.findall(r"0x[0-9A-Fa-f]+", initializer.split("};", 1)[0])]
    actual = UUID(fields=(values[0], values[1], values[2], values[3], values[4],
                          int.from_bytes(bytes(values[5:]), "big")))
    assert actual == UUID(guid)


def main(source):
    test_registration(False)
    test_registration(True)
    inc = source / "Mu_Basecore/MdePkg/Include"
    arch = {"x86_64": "X64", "aarch64": "AArch64"}[platform.machine()]
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "physical-esp"
        subprocess.run(
            ["cc", "-Wall", "-Wextra", "-Werror", "-fshort-wchar", "-Wno-unused-function",
             "-I", inc, "-I", inc / arch, "-I", CODE, HERE / "test-physical-esp.c", "-o", exe],
            check=True,
        )
        subprocess.run([exe], check=True, timeout=10)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware_source", type=Path)
    main(parser.parse_args().firmware_source)
