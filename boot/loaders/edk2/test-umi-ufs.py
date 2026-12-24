#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compile the actual Umi DMA adapter against host boot-services stubs."""
import os
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile
from zlib import crc32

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


def test_survey_registration():
    helper = runpy.run_path(str(HERE / "prepare-umi-smmu-survey.py"))
    with tempfile.TemporaryDirectory() as directory:
        target = Path(directory)
        (target / "Drivers").mkdir()
        dsc, fdf = target / "test.dsc", target / "test.fdf"
        dsc.write_text("[Components]\n", encoding="utf-8")
        fdf.write_text(helper["ANCHOR"], encoding="utf-8")

        def replace_once(path, old, new):
            text = path.read_text(encoding="utf-8")
            assert text.count(old) == 1
            path.write_text(text.replace(old, new), encoding="utf-8")

        helper["prepare"](target, DRIVER.parent, dsc, fdf, replace_once, True)
        assert helper["MODULE"] in dsc.read_text(encoding="utf-8")
        assert "INF " + helper["MODULE"] in fdf.read_text(encoding="utf-8")


test_survey_registration()


def test_survey_log():
    parse = runpy.run_path(str(HERE / "verify-umi-smmu-survey.py"))["parse"]
    log = ("UMI_SMMU_SURVEY begin\n"
           "UMI_SMMU_SURVEY CR0=00250406 ID0=4C017E57 ID1=6000004A\n"
           "UMI_SMMU_SURVEY slot=4 SMR=84020820 S2CR=00000004 UFS=0\n"
           "UMI_SMMU_SURVEY end groups=87 active=1\n")
    assert parse(log)[-1] == {4: (0x84020820, 4, 0)}
    for damaged in (log.replace("end groups", "edd groups"),
                    log.replace("UFS=0", "UFS=1"),
                    log.replace("active=1", "active=2"),
                    log.replace("slot=4", "slot=87"),
                    log.replace("ID0=4C017E57", "ID0=FFFFFFFF")):
        try:
            parse(damaged)
        except ValueError:
            continue
        raise AssertionError("damaged survey accepted")


test_survey_log()


def test_survey_dxe(exe):
    verify = runpy.run_path(str(HERE / "verify-umi-smmu-survey.py"))["verify"]
    output = subprocess.check_output([exe], text=True)
    first, second = (''.join(line for line in output.splitlines(True) if tag in line)
                     for tag in ('v2.1', 'v2.2'))
    result, detail = verify(output, require_crc=True)
    assert result[-1] == {4: (0x84020820, 4, 0)} and 'v2.1 and v2.2' in detail
    bad_end = first.replace('SURVEY v2.1 end groups', 'SUBVEY v2.1 edd grotps')
    bad_slot = second.replace('00000004', '00000005')
    assert verify(bad_end + second, True)[0] == verify(first + bad_slot, True)[0] == result
    changed = crc32(struct.pack('<6I', 0x00250406, 0x4C017E57, 0x6000004A, 4, 0x84020820, 5))
    conflict = bad_slot.replace('b41e5c6c', f'{changed:08x}')
    assert verify(conflict, True)[0] != result
    def relay(tag, frame):
        prefix = f'[  9.0] umi kernel: UMI_RELAY {tag} '
        lines = frame.splitlines()
        return ''.join(prefix + line + '\n' for line in [*lines, f'records={len(lines)}'])

    journal = relay('archive', conflict) + relay('current', output)
    assert verify(journal, relay='current')[0] == result
    assert verify(journal, relay='archive')[0] != result
    for invalid in (journal + journal, journal.replace('records=8', 'records=7'),
                    relay('archive', first), relay('current', bad_slot)):
        try:
            verify(invalid, relay='current')
        except ValueError:
            continue
        raise AssertionError('invalid relay accepted')
    for damaged in (bad_end + bad_slot, first + conflict, output + output, journal,
                    first.replace('v2.1 ', '').split(' crc32=')[0],
                    first.replace('UFS=0', 'UFS=2'), second.replace('active=1', 'active=0')):
        try:
            verify(damaged, require_crc=True)
        except ValueError:
            continue
        raise AssertionError('invalid survey accepted')
    print('Umi SMMU DXE snapshot and CRC replay tests passed')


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
                        ("SurveyTest", [*controller_flags, "-Wno-unused-function"]),
                        ("ControllerTest", [*controller_flags, "-DUMI_UFS_RESERVED_CONTEXT_BANK=3"]),
                        ("ControllerTest", [*controller_flags, "-DUMI_UFS_RESERVED_CONTEXT_BANK=73"])):
        exe = root / test
        subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Wextra", "-Werror", *flags,
                        "-I", str(root), "-I", str(DRIVER), "-I", str(DRIVER.parent / "UmiSmmuSurveyDxe"),
                        str(TEST / f"{test}.c"), "-o", str(exe)], check=True)
        if test == "SurveyTest":
            test_survey_dxe(exe)
        else:
            subprocess.run([str(exe)], check=True)
