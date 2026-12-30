# SPDX-License-Identifier: GPL-2.0-only
from ctypes.util import find_library
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
UI = ROOT / "devices/xiaomi/umi/menu"
RECOVERY = ROOT / "distributions/fnos/recovery"
BOOT = ROOT / "boot/loaders/u-boot"


@unittest.skipUnless(sys.platform.startswith("linux"), "requires Linux")
class MenuTests(unittest.TestCase):
    def test_read_only_reports(self):
        for kind, end in (("inventory", "END UMI_EFI_RECOVERY/1"), ("topology", "END UFS topology")):
            run = subprocess.run(["sh", RECOVERY / "init", kind], capture_output=True,
                                 check=True, text=True, timeout=10)
            self.assertEqual(run.stdout.splitlines()[-1], end)

    def test_rotated_framebuffer(self):
        if not (shutil.which("cc") and find_library("cairo") and find_library("freetype")
                and Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf").exists()):
            self.skipTest("needs a Linux compiler and Umi menu build dependencies")
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            with (work / "umi-assets.h").open("wb") as header:
                subprocess.run([sys.executable, UI / "assets.py"], stdout=header, check=True)
            flags = ["cc", "-O2", "-Wall", "-Wextra", "-Werror", "-I", UI,
                     "-I", work, "-I", BOOT, "-I", RECOVERY]
            fixture = Path(__file__).with_name("umi_menu_fixture.c")
            subprocess.run([*flags, fixture, UI / "umi-ui.c", "-o", work / "test"], check=True)
            subprocess.run([work / "test"], check=True)
            subprocess.run([*flags, "-D_GNU_SOURCE", "-fsyntax-only", RECOVERY / "menu.c"],
                           check=True)
