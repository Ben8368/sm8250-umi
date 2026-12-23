#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Register the Umi SMMU survey as a build component and optionally in the FV."""
import shutil

MODULE = "umiLinuxPkg/Drivers/UmiSmmuSurveyDxe/UmiSmmuSurveyDxe.inf"
ANCHOR = "INF MdeModulePkg/Application/BootManagerMenuApp/BootManagerMenuApp.inf"


def prepare(target, overlay, dsc, fdf, replace_once, enabled):
    shutil.copytree(overlay / "UmiSmmuSurveyDxe", target / "Drivers/UmiSmmuSurveyDxe")
    with dsc.open("a", encoding="utf-8", newline="") as stream:
        stream.write(f"\n[Components]\n  {MODULE}\n")
    if enabled:
        replace_once(fdf, ANCHOR, ANCHOR + "\n  INF " + MODULE)
