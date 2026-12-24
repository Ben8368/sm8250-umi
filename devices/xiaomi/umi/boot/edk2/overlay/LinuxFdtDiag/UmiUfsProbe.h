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
      return Ufs && DevicePathNodeLength (Path) == sizeof (*Path);
    }
    if (DevicePathType (Path) == END_DEVICE_PATH_TYPE ||
        DevicePathNodeLength (Path) < sizeof (*Path)) {
      return FALSE;
    }
    if (DevicePathType (Path) == MEDIA_DEVICE_PATH) {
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
  UINT32 EntrySize;
  UINT64 Bytes, Blocks;

  if (Header == NULL || BlockSize < sizeof (*Header) ||
      Header->Header.Signature != EFI_PTAB_HEADER_ID ||
      Header->Header.Revision != 0x00010000U || Header->Header.Reserved != 0 ||
      Header->Header.HeaderSize < sizeof (*Header) || Header->Header.HeaderSize > BlockSize ||
      Header->MyLBA != PRIMARY_PART_HEADER_LBA || Header->AlternateLBA != LastBlock ||
      Header->PartitionEntryLBA <= Header->MyLBA ||
      Header->PartitionEntryLBA >= Header->FirstUsableLBA ||
      Header->FirstUsableLBA > Header->LastUsableLBA || Header->LastUsableLBA >= LastBlock) {
    return FALSE;
  }
  // Check space for both arrays without adding an untrusted LBA to a length.
  EntrySize = Header->SizeOfPartitionEntry;
  if (EntrySize < sizeof (EFI_PARTITION_ENTRY) || (EntrySize & (EntrySize - 1)) != 0 ||
      Header->NumberOfPartitionEntries == 0) {
    return FALSE;
  }
  Bytes = (UINT64)Header->NumberOfPartitionEntries * EntrySize;
  Blocks = (Bytes + BlockSize - 1) / BlockSize;
  return Blocks <= Header->FirstUsableLBA - Header->PartitionEntryLBA &&
         Blocks < LastBlock - Header->LastUsableLBA;
}
