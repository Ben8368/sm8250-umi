// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include <Uefi/UefiGpt.h>
#include <Library/DevicePathLib.h>

// Accept only whole-disk UFS paths. Reject partition and malformed nodes.
STATIC BOOLEAN
IsUfsDiskPath (EFI_DEVICE_PATH_PROTOCOL *Path)
{
  UINTN Count;
  BOOLEAN Ufs = FALSE;

  for (Count = 0; Path != NULL && Count < 256; Count++) {
    if (IsDevicePathEnd (Path)) {
      return Ufs;
    }
    if (DevicePathType (Path) == END_DEVICE_PATH_TYPE ||
        DevicePathNodeLength (Path) < sizeof (*Path)) {
      return FALSE;
    }
    if (DevicePathType (Path) == MEDIA_DEVICE_PATH && DevicePathSubType (Path) == MEDIA_HARDDRIVE_DP) {
      return FALSE;
    }
    if (DevicePathType (Path) == MESSAGING_DEVICE_PATH && DevicePathSubType (Path) == MSG_UFS_DP) {
      if (Ufs || DevicePathNodeLength (Path) != sizeof (UFS_DEVICE_PATH)) {
        return FALSE;
      }
      Ufs = TRUE;
    }
    Path = NextDevicePathNode (Path);
  }
  return FALSE;
}

STATIC BOOLEAN
IsPrimaryGptHeader (CONST EFI_PARTITION_TABLE_HEADER *Header, UINT32 BlockSize, EFI_LBA LastBlock)
{
  return Header->Header.Signature == EFI_PTAB_HEADER_ID &&
         Header->Header.HeaderSize >= sizeof (*Header) && Header->Header.HeaderSize <= BlockSize &&
         Header->MyLBA == PRIMARY_PART_HEADER_LBA && Header->AlternateLBA <= LastBlock &&
         Header->FirstUsableLBA <= Header->LastUsableLBA && Header->LastUsableLBA < Header->AlternateLBA;
}
