// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#ifdef FNOS_ESP
#include <Library/BaseMemoryLib.h>
#include <Library/DevicePathLib.h>
#include <Library/UefiLib.h>

STATIC EFI_STATUS
CheckNativeEsp (EFI_HANDLE Device)
{
  STATIC CONST UINT8 Expected[16] = FNOS_ESP_SIGNATURE;
  EFI_DEVICE_PATH_PROTOCOL *Path;
  HARDDRIVE_DEVICE_PATH    *Partition;
  UINTN                    Count, Matches;

  Path = DevicePathFromHandle (Device);
  Matches = 0;
  for (Count = 0; Path != NULL && Count < 256; Count++) {
    if (IsDevicePathEnd (Path)) {
      if (Matches == 1) {
        Print (L"EFI_ESP accepted GPT partition\r\n");
        return EFI_SUCCESS;
      }
      return EFI_UNSUPPORTED;
    }
    if (DevicePathType (Path) == END_DEVICE_PATH_TYPE ||
        DevicePathNodeLength (Path) < sizeof (*Path)) {
      return EFI_COMPROMISED_DATA;
    }
    if (DevicePathType (Path) == MEDIA_DEVICE_PATH &&
        DevicePathSubType (Path) == MEDIA_HARDDRIVE_DP) {
      if (DevicePathNodeLength (Path) != sizeof (*Partition)) {
        return EFI_COMPROMISED_DATA;
      }
      Partition = (HARDDRIVE_DEVICE_PATH *)Path;
      if (Partition->MBRType != MBR_TYPE_EFI_PARTITION_TABLE_HEADER ||
          Partition->SignatureType != SIGNATURE_TYPE_GUID ||
          CompareMem (Partition->Signature, Expected, sizeof (Expected)) != 0) {
        return EFI_UNSUPPORTED;
      }
      Matches++;
    }
    Path = NextDevicePathNode (Path);
  }
  return EFI_COMPROMISED_DATA;
}
#endif
