// SPDX-License-Identifier: GPL-2.0-only
#include "LinuxBoot.h"
#include "LinuxPayload.h"
#include "LinuxEsp.h"
#include "LandscapeConsole.h"
#include <Library/BaseMemoryLib.h>
#include <Library/DevicePathLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>
#include <Protocol/BlockIo.h>
#include <Protocol/LoadedImage.h>

#ifndef FNOS_ESP
// Exact hardware vendor path published by the pinned UmiRamPayloadDxe.
STATIC CONST EFI_GUID mRamGuid = {
  0x684577D8, 0x2902, 0x4B57, { 0x9E, 0x05, 0x49, 0xF5, 0xB4, 0xBA, 0x4B, 0x57 }
};
#endif

#ifdef FNOS_EFI
STATIC CHAR16 mOptions[] = UMI_NATIVE_OPTIONS;
#else
STATIC CHAR16 mOptions[] =
  L"rdinit=/umi-efi umi_efi=ram2 " EFI_MODE L" panic=10 console=tty0 loglevel=7 "
  L"pd_ignore_unused clk_ignore_unused regulator_ignore_unused "
  L"fbcon=font:TER16x32,rotate:3 pstore.backend=ramoops swiotlb=2048";
#endif

EFI_STATUS EFIAPI
UmiBootMain (EFI_HANDLE Parent, EFI_SYSTEM_TABLE *SystemTable)
{
  EFI_LOADED_IMAGE_PROTOCOL  *Self;
#ifndef FNOS_ESP
  EFI_BLOCK_IO_PROTOCOL      *Block;
  EFI_DEVICE_PATH_PROTOCOL   *Path;
#endif
  EFI_STATUS                 Status;

  Print (L"UMI_EFI_RAM2 checking Umi RAM device\r\n");
  Status = gBS->HandleProtocol (Parent, &gEfiLoadedImageProtocolGuid, (VOID **)&Self);
  if (EFI_ERROR (Status)) {
    return Status;
  }

#ifdef FNOS_ESP
  Status = CheckNativeEspPath (DevicePathFromHandle (Self->DeviceHandle));
  if (EFI_ERROR (Status)) {
    return Status;
  }
  return LaunchProbe (Parent, Self->DeviceHandle, mOptions, sizeof (mOptions), AuditLinuxHandoff, NULL, FALSE);
#else
  Path = DevicePathFromHandle (Self->DeviceHandle);
  if ((Path == NULL) || (DevicePathType (Path) != HARDWARE_DEVICE_PATH) ||
      (DevicePathSubType (Path) != HW_VENDOR_DP) || (DevicePathNodeLength (Path) != sizeof (VENDOR_DEVICE_PATH)) ||
      !CompareGuid (&((VENDOR_DEVICE_PATH *)Path)->Guid, &mRamGuid) ||
      !IsDevicePathEnd (NextDevicePathNode (Path))) {
    Print (L"UMI_EFI_RAM2 refused non-Umi RAM path\r\n");
    return EFI_UNSUPPORTED;
  }

  Status = gBS->HandleProtocol (Self->DeviceHandle, &gEfiBlockIoProtocolGuid, (VOID **)&Block);
  if (EFI_ERROR (Status) || (Block->Media == NULL) || !Block->Media->ReadOnly ||
      (Block->Media->BlockSize != 512) || (Block->Media->LastBlock != (80 * SIZE_1MB / 512) - 1)) {
    Print (L"UMI_EFI_RAM2 refused unexpected RAM geometry\r\n");
    return EFI_UNSUPPORTED;
  }

  return LaunchProbe (Parent, Self->DeviceHandle, mOptions, sizeof (mOptions), AuditLinuxHandoff, NULL, TRUE);
#endif
}
