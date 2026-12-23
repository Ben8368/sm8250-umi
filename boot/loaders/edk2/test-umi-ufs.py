#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compile the actual Umi DMA adapter against host boot-services stubs."""
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
TEST = HERE / "tests/umi-ufs"
DRIVER = HERE.parents[2] / "devices/xiaomi/umi/boot/edk2/overlay/UmiUfsDxe"


def test_registration():
    helper = runpy.run_path(str(HERE / "prepare-umi-ufs.py"))
    with tempfile.TemporaryDirectory() as directory:
        target = Path(directory) / "umiLinuxPkg"
        (target / "Include").mkdir(parents=True)
        (target / "Drivers").mkdir()
        (target / "Application/LinuxFdtDiag").mkdir(parents=True)
        dsc, fdf = target / "test.dsc", target / "test.fdf"
        dsc.write_text("[Components]\n", encoding="utf-8")
        fdf.write_text(helper["ANCHOR"], encoding="utf-8")
        options = Path(directory) / helper["BOOT_OPTIONS"]
        options.parent.mkdir(parents=True)
        options.write_text("RegisterFvBootOption (BootOption[i].AppGuid, BootOption[i].AppName, (UINTN)-1,",
                           encoding="utf-8")
        passthru = Path(directory) / helper["UFS_PASS"]
        passthru.parent.mkdir(parents=True)
        passthru.write_text("EFI_STATUS\nEFIAPI\nUfsPassThruPassThru (\n"
                            "  if ((Packet->SenseDataLength != 0) && (Packet->SenseData == NULL)) {",
                            encoding="utf-8")

        def replace_once(path, old, new):
            text = path.read_text(encoding="utf-8")
            assert text.count(old) == 1
            path.write_text(text.replace(old, new), encoding="utf-8")

        helper["prepare"](target, DRIVER.parent, dsc, fdf, replace_once, Path(directory))
        for module in (helper["ADAPTER"], *helper["STACK"], helper["PARTITION"]):
            assert f"INF {module}" in fdf.read_text(encoding="utf-8")
        assert "UefiScsiLib|" in dsc.read_text(encoding="utf-8")
        assert (target / "Drivers/UmiUfsDxe/UmiUfsDma.c").is_file()
        assert "BootOption[i].AppName, 0," in options.read_text(encoding="utf-8")
        assert "UmiUfsReadOnlyCommand" in passthru.read_text(encoding="utf-8")
        assert (Path(directory) / helper["UFS_READ_ONLY"]).is_file()


test_registration()

with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    for name in ("Uefi.h", "PiDxe.h", "Protocol/UfsHostController.h", "Library/BaseLib.h",
                 "Library/BaseMemoryLib.h", "Library/CacheMaintenanceLib.h", "Library/DxeServicesTableLib.h",
                 "Library/MemoryAllocationLib.h", "Library/UefiBootServicesTableLib.h", "Protocol/DevicePath.h",
                 "Protocol/UfsHostControllerPlatform.h", "Library/DevicePathLib.h", "Library/IoLib.h",
                 "Library/TimerLib.h", "Library/DebugLib.h"):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'#include "{(TEST / "Host.h").as_posix()}"\n', encoding="utf-8")
    controller_flags = ["-DUMI_CONTROLLER_TEST", "-Wno-unused-parameter"]
    for test, flags in (("DmaTest", []), ("ControllerTest", controller_flags),
                        ("ControllerTest", [*controller_flags, "-DUMI_UFS_RESERVED_CONTEXT_BANK=3"])):
        exe = root / test
        subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Wextra", "-Werror", *flags,
                        "-I", str(root), "-I", str(DRIVER), str(TEST / f"{test}.c"), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)
