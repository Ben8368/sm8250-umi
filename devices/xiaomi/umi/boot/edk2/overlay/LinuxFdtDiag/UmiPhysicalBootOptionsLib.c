// SPDX-License-Identifier: GPL-2.0-only
#include <Uefi.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/PlatformBootOptionsLib.h>

STATIC EFI_GUID mPhysicalEspBootGuid = {
  0x630183D1, 0x4656, 0x43B5, { 0x8B, 0x4A, 0xF3, 0xD3, 0x57, 0xB9, 0x06, 0x6A }
};

VOID
GetPlatformBootOptions (
  OUT EFI_PLATFORM_BOOT_OPTION **BootOption,
  OUT UINT8                    *BootOptionCount
  )
{
  *BootOptionCount = 0;
  *BootOption = AllocateZeroPool (sizeof (**BootOption));
  if (*BootOption == NULL) {
    return;
  }
  (*BootOption)->AppName = L"Umi fnOS (UFS)";
  (*BootOption)->AppGuid = &mPhysicalEspBootGuid;
  (*BootOption)->LoadAttribute = LOAD_OPTION_ACTIVE;
  *BootOptionCount = 1;
}
