// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include <Uefi/UefiGpt.h>
#include <Protocol/BlockIo.h>
#include <Library/BaseMemoryLib.h>
#include <Library/UefiBootServicesTableLib.h>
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


// Bound DMA and memory use even when a disk advertises a huge entry count.
#define UMI_GPT_ARRAY_LIMIT SIZE_1MB

STATIC EFI_STATUS
ReadGptHeader (EFI_BLOCK_IO_PROTOCOL *Block, UINT32 MediaId, EFI_LBA Lba,
               UINTN Size, VOID *Buffer, EFI_PARTITION_TABLE_HEADER *Header)
{
  EFI_STATUS Status;
  UINT32 Actual, Expected;

  Status = Block->ReadBlocks (Block, MediaId, Lba, Size, Buffer);
  if (EFI_ERROR (Status)) {
    return Status;
  }
  CopyMem (Header, Buffer, sizeof (*Header));
  // This probe supports only the fixed GPT 1.0 header.
  if (Header->Header.HeaderSize != sizeof (*Header)) {
    return EFI_UNSUPPORTED;
  }
  Expected = Header->Header.CRC32;
  Header->Header.CRC32 = 0;
  Status = gBS->CalculateCrc32 (Header, sizeof (*Header), &Actual);
  if (EFI_ERROR (Status)) {
    return Status;
  }
  return Actual == Expected ? EFI_SUCCESS : EFI_CRC_ERROR;
}

STATIC EFI_STATUS
VerifyUfsGpt (EFI_BLOCK_IO_PROTOCOL *Block, VOID *Buffer)
{
  EFI_PARTITION_TABLE_HEADER Primary, Backup;
  EFI_STATUS Status;
  UINT32 Actual, MediaId = Block->Media->MediaId;
  EFI_LBA BackupEntries, Last = Block->Media->LastBlock;
  UINTN Size = Block->Media->BlockSize;
  UINT64 Bytes;
  UINTN Transfer;
  VOID *Mirror = (UINT8 *)Buffer + UMI_GPT_ARRAY_LIMIT;

  Status = ReadGptHeader (Block, MediaId, PRIMARY_PART_HEADER_LBA, Size, Buffer, &Primary);
  if (EFI_ERROR (Status)) {
    return Status;
  }
  if (!IsPrimaryGptHeader (&Primary, (UINT32)Size, Last)) {
    return EFI_VOLUME_CORRUPTED;
  }
  Bytes = (UINT64)Primary.NumberOfPartitionEntries * Primary.SizeOfPartitionEntry;
  if (Bytes > UMI_GPT_ARRAY_LIMIT) {
    return EFI_UNSUPPORTED;
  }
  Transfer = ((UINTN)Bytes + Size - 1) / Size * Size;
  Status = ReadGptHeader (Block, MediaId, Last, Size, Mirror, &Backup);
  if (EFI_ERROR (Status)) {
    return Status;
  }
  // Normalize only the copy-specific fields after checking the backup range.
  if (Backup.MyLBA != Last || Backup.AlternateLBA != Primary.MyLBA ||
      Backup.PartitionEntryLBA <= Primary.LastUsableLBA ||
      Backup.PartitionEntryLBA > Last - Transfer / Size) {
    return EFI_VOLUME_CORRUPTED;
  }
  Backup.MyLBA = Primary.MyLBA;
  Backup.AlternateLBA = Last;
  BackupEntries = Backup.PartitionEntryLBA;
  Backup.PartitionEntryLBA = Primary.PartitionEntryLBA;
  if (CompareMem (&Primary, &Backup, sizeof (Primary)) != 0) {
    return EFI_VOLUME_CORRUPTED;
  }
  Status = Block->ReadBlocks (Block, MediaId, Primary.PartitionEntryLBA, Transfer, Buffer);
  if (EFI_ERROR (Status)) {
    return Status;
  }
  Status = gBS->CalculateCrc32 (Buffer, (UINTN)Bytes, &Actual);
  if (EFI_ERROR (Status) || Actual != Primary.PartitionEntryArrayCRC32) {
    return EFI_ERROR (Status) ? Status : EFI_CRC_ERROR;
  }
  Status = Block->ReadBlocks (Block, MediaId, BackupEntries, Transfer, Mirror);
  if (EFI_ERROR (Status)) {
    return Status;
  }
  // Identical bytes and identical expected CRCs establish both array checks.
  return CompareMem (Buffer, Mirror, (UINTN)Bytes) == 0 ? EFI_SUCCESS : EFI_VOLUME_CORRUPTED;
}
