// SPDX-License-Identifier: GPL-2.0-only
// Separate QEMU fixture. Never put this application in an Android wrapper.
#include "LinuxBoot.h"
#include "LinuxPayload.h"
#include "LinuxEsp.h"
#include <Guid/Fdt.h>
#include <Library/FdtLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>
#include <Protocol/LoadedImage.h>

#ifdef FNOS_EFI
STATIC CHAR16 mOptions[] = VIRT_NATIVE_OPTIONS;
#else
STATIC CHAR16 mOptions[] = VIRT_CONSOLE L" rdinit=/umi-efi umi_efi=ram2 " EFI_MODE L" loglevel=7 panic=5";
#endif

STATIC EFI_STATUS
CheckVirt (VOID)
{
  VOID         *Fdt;
  CONST VOID   *Data;
  INT32        Size;

  if (EFI_ERROR (EfiGetSystemConfigurationTable (&gFdtTableGuid, &Fdt)) ||
      (Fdt == NULL) || (FdtCheckHeader (Fdt) != 0)) {
    return EFI_NOT_FOUND;
  }

  Data = FdtGetProp (Fdt, 0, "compatible", &Size);
  if ((Data == NULL) || (Size != sizeof ("linux,dummy-virt")) ||
      (CompareMem (Data, "linux,dummy-virt", sizeof ("linux,dummy-virt")) != 0)) {
    return EFI_UNSUPPORTED;
  }

  return EFI_SUCCESS;
}

EFI_STATUS EFIAPI
VirtBootMain (EFI_HANDLE Parent, EFI_SYSTEM_TABLE *SystemTable)
{
  EFI_LOADED_IMAGE_PROTOCOL  *Self;
  EFI_STATUS                 Status;

  Print (L"VIRT_EFI_RAM2 QEMU test only\r\n");
  Status = CheckVirt ();
  if (!EFI_ERROR (Status)) {
    Status = gBS->HandleProtocol (Parent, &gEfiLoadedImageProtocolGuid, (VOID **)&Self);
  }

  if (EFI_ERROR (Status)) {
    return Status;
  }

#ifdef FNOS_ESP
  Status = CheckNativeEspPath (DevicePathFromHandle (Self->DeviceHandle));
  if (EFI_ERROR (Status)) {
    return Status;
  }
#endif
  return LaunchProbe (Parent, Self->DeviceHandle, mOptions, sizeof (mOptions), CheckVirt, NULL, FALSE);
}
