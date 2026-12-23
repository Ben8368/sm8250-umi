#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Include the experimental Umi UFS handoff adapter and EDK II storage stack."""
import shutil

BOOT_OPTIONS = "Silicon/Silicium/SiliciumPkg/Library/MsBootOptionsLib/MsBootOptionsLib.c"
UFS_PASS = "Mu_Basecore/MdeModulePkg/Bus/Ufs/UfsPassThruDxe/UfsPassThru.c"
UFS_READ_ONLY = "Mu_Basecore/MdeModulePkg/Bus/Ufs/UfsPassThruDxe/UmiUfsReadOnly.h"
STACK = (
    "MdeModulePkg/Bus/Ufs/UfsPassThruDxe/UfsPassThruDxe.inf",
    "MdeModulePkg/Bus/Scsi/ScsiBusDxe/ScsiBusDxe.inf",
    "MdeModulePkg/Bus/Scsi/ScsiDiskDxe/ScsiDiskDxe.inf",
)
PARTITION = "MdeModulePkg/Universal/Disk/PartitionDxe/PartitionDxe.inf"
ADAPTER = "umiLinuxPkg/Drivers/UmiUfsDxe/UmiUfsDxe.inf"
ANCHOR = "INF MdeModulePkg/Application/BootManagerMenuApp/BootManagerMenuApp.inf"


def prepare(target, overlay, dsc, fdf, replace_once, source):
    shutil.copytree(overlay / "UmiUfsDxe", target / "Drivers/UmiUfsDxe")
    shutil.copy2(overlay / "UmiUfsDxe/UmiUfsControl.h", target / "Application/LinuxFdtDiag/UmiUfsControl.h")
    shutil.copy2(overlay / "UmiUfsDxe/UmiUfsReadOnly.h", source / UFS_READ_ONLY)
    declaration = "EFI_STATUS\nEFIAPI\nUfsPassThruPassThru ("
    replace_once(source / UFS_PASS, declaration, '#include "UmiUfsReadOnly.h"\n\n' + declaration)
    check = "  if ((Packet->SenseDataLength != 0) && (Packet->SenseData == NULL)) {"
    replace_once(source / UFS_PASS, check,
                 "  if (!UmiUfsReadOnlyCommand (Packet->Cdb, Packet->CdbLength, Packet->DataDirection,\n"
                 "                              Packet->OutTransferLength, Packet->InTransferLength)) {\n"
                 "    return EFI_WRITE_PROTECTED;\n  }\n\n" + check)
    modules = (ADAPTER, *STACK, PARTITION)
    if PARTITION in fdf.read_text(encoding="utf-8") or any(
        PARTITION in p.read_text(encoding="utf-8")
        for p in (target / "Include").glob("*LINUX.inc")
    ):
        raise SystemExit("unexpected existing Umi partition driver in firmware volume")
    replace_once(fdf, ANCHOR, ANCHOR + "\n  " + "\n  ".join("INF " + m for m in modules))
    # Try the physical UFS option before the vendor's native storage fallback.
    replace_once(source / BOOT_OPTIONS,
                 "RegisterFvBootOption (BootOption[i].AppGuid, BootOption[i].AppName, (UINTN)-1,",
                 "RegisterFvBootOption (BootOption[i].AppGuid, BootOption[i].AppName, 0,")
    # PartitionDxe is already declared by the pinned platform DSC include.
    with dsc.open("a", encoding="utf-8", newline="") as stream:
        stream.write("\n[LibraryClasses]\n  UefiScsiLib|MdePkg/Library/UefiScsiLib/UefiScsiLib.inf\n")
        stream.write("\n[Components]\n" + "".join(f"  {m}\n" for m in (ADAPTER, *STACK)))
