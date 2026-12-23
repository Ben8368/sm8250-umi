// SPDX-License-Identifier: GPL-2.0-only
// FV boot option. Storage is supplied by the platform's UFS driver.
#include "LinuxBoot.h"
#include "LinuxPayload.h"
#include "PhysicalEsp.h"
#ifdef UMI_UFS_PROBE
#include "UmiUfsProbe.h"
#include "UmiUfsControl.h"
#include <Library/BaseLib.h>
#endif
#include "LandscapeConsole.h"
#include <Library/DebugLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/UefiBootManagerLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>
#include <Protocol/BlockIo.h>
#include <Protocol/PartitionInfo.h>
#include <Protocol/SimpleFileSystem.h>

#ifdef UMI_UFS_PROBE
STATIC CONST EFI_GUID mRamGuid = {
  0x684577D8, 0x2902, 0x4B57, { 0x9E, 0x05, 0x49, 0xF5, 0xB4, 0xBA, 0x4B, 0x57 }
};

// Read and verify the primary GPT header through the physical UFS Block I/O driver.
STATIC EFI_STATUS
ReadUfsGpt (VOID)
{
  EFI_HANDLE *Handles;
  EFI_BLOCK_IO_PROTOCOL *Block;
  EFI_PARTITION_TABLE_HEADER *Header;
  EFI_STATUS Status, Result = EFI_NOT_FOUND;
  UINTN Count, Index, Size, Alignment, Pages;
  UINT32 Expected, Actual;

  Status = gBS->LocateHandleBuffer (ByProtocol, &gEfiBlockIoProtocolGuid, NULL, &Count, &Handles);
  if (EFI_ERROR (Status)) {
    return Status;
  }
  for (Index = 0; Index < Count; Index++) {
    if (!IsUfsDiskPath (DevicePathFromHandle (Handles[Index])) ||
        EFI_ERROR (gBS->HandleProtocol (Handles[Index], &gEfiBlockIoProtocolGuid, (VOID **)&Block)) ||
        Block->Media == NULL || !Block->Media->MediaPresent || Block->Media->LogicalPartition) {
      continue;
    }
    Size = Block->Media->BlockSize;
    Alignment = Block->Media->IoAlign;
    if (Size < sizeof (*Header) || Size > SIZE_64KB || Block->Media->LastBlock < 2 ||
        Alignment > SIZE_64KB || (Alignment != 0 && (Alignment & (Alignment - 1)) != 0)) {
      continue;
    }
    Pages = EFI_SIZE_TO_PAGES (Size);
    Header = AllocateAlignedPages (Pages, Alignment > EFI_PAGE_SIZE ? Alignment : EFI_PAGE_SIZE);
    if (Header == NULL) {
      Result = EFI_OUT_OF_RESOURCES;
      continue;
    }
    Status = Block->ReadBlocks (Block, Block->Media->MediaId, PRIMARY_PART_HEADER_LBA, Size, Header);
    if (EFI_ERROR (Status)) {
      DEBUG ((DEBUG_ERROR, "UmiEsp: UFS block read failed %r\n", Status));
    }
    if (!EFI_ERROR (Status) && IsPrimaryGptHeader (Header, (UINT32)Size, Block->Media->LastBlock)) {
      Expected = Header->Header.CRC32;
      Header->Header.CRC32 = 0;
      Status = gBS->CalculateCrc32 (Header, Header->Header.HeaderSize, &Actual);
      if (!EFI_ERROR (Status) && Actual == Expected) {
        Result = EFI_SUCCESS;
        DEBUG ((DEBUG_ERROR, "UmiEsp: physical UFS GPT read verified\n"));
      }
    }
    FreeAlignedPages (Header, Pages);
    if (!EFI_ERROR (Result)) {
      break;
    }
  }
  FreePool (Handles);
  return Result;
}

// The test device may have no EFI system partition. Use only the known read-only RAM FAT.
STATIC EFI_STATUS
FindRamFilesystem (EFI_HANDLE *Selected)
{
  EFI_HANDLE *Handles;
  EFI_BLOCK_IO_PROTOCOL *Block;
  EFI_DEVICE_PATH_PROTOCOL *Path;
  EFI_STATUS Status;
  UINTN Count, Index, Matches = 0;

  *Selected = NULL;
  Status = gBS->LocateHandleBuffer (ByProtocol, &gEfiSimpleFileSystemProtocolGuid, NULL, &Count, &Handles);
  if (EFI_ERROR (Status)) {
    return Status;
  }
  for (Index = 0; Index < Count; Index++) {
    Path = DevicePathFromHandle (Handles[Index]);
    if (Path == NULL || DevicePathType (Path) != HARDWARE_DEVICE_PATH ||
        DevicePathSubType (Path) != HW_VENDOR_DP || DevicePathNodeLength (Path) != sizeof (VENDOR_DEVICE_PATH) ||
        !CompareGuid (&((VENDOR_DEVICE_PATH *)Path)->Guid, &mRamGuid) ||
        !IsDevicePathEnd (NextDevicePathNode (Path)) ||
        EFI_ERROR (gBS->HandleProtocol (Handles[Index], &gEfiBlockIoProtocolGuid, (VOID **)&Block)) ||
        Block->Media == NULL || !Block->Media->ReadOnly || Block->Media->BlockSize != 512 ||
        Block->Media->LastBlock != (80 * SIZE_1MB / 512) - 1) {
      continue;
    }
    *Selected = Handles[Index];
    Matches++;
  }
  FreePool (Handles);
  return Matches == 1 ? EFI_SUCCESS : (Matches == 0 ? EFI_NOT_FOUND : EFI_NO_MAPPING);
}
#endif

STATIC EFI_STATUS
BootPhysical (EFI_HANDLE Parent)
{
  STATIC CHAR16 Options[] = UMI_NATIVE_OPTIONS;
  EFI_HANDLE *Handles, Selected;
  EFI_PARTITION_INFO_PROTOCOL *Partition;
  EFI_STATUS Status;
  UINTN      Count, Index, Matches;

  // Connect available platform drivers before enumerating filesystem handles.
  DEBUG ((DEBUG_ERROR, "UmiEsp: connecting UFS storage\n"));
  EfiBootManagerConnectAll ();
#ifdef UMI_UFS_PROBE
  Status = ReadUfsGpt ();
  if (EFI_ERROR (Status)) {
    DEBUG ((DEBUG_ERROR, "UmiEsp: physical UFS GPT read failed %r\n", Status));
    return Status;
  }
#endif
  Status = gBS->LocateHandleBuffer (ByProtocol, &gEfiSimpleFileSystemProtocolGuid,
                                    NULL, &Count, &Handles);
  if (EFI_ERROR (Status)) {
    DEBUG ((DEBUG_ERROR, "UmiEsp: filesystem lookup %r\n", Status));
    Print (L"Umi physical ESP unavailable: %r\r\n", Status);
    return Status;
  }

  Selected = NULL;
  Matches = 0;
  for (Index = 0; Index < Count; Index++) {
    Status = gBS->HandleProtocol (Handles[Index], &gEfiPartitionInfoProtocolGuid, (VOID **)&Partition);
    if (!EFI_ERROR (Status) && (Partition->Type == PARTITION_TYPE_GPT) && Partition->System &&
        !EFI_ERROR (CheckPhysicalEspPath (DevicePathFromHandle (Handles[Index])))) {
      Selected = Handles[Index];
      Matches++;
    }
  }
  FreePool (Handles);
  if (Matches != 1) {
    DEBUG ((DEBUG_ERROR, "UmiEsp: matching UFS partitions %u\n", Matches));
#ifdef UMI_UFS_PROBE
    if (Matches == 0) {
      Status = FindRamFilesystem (&Selected);
      if (!EFI_ERROR (Status)) {
        DEBUG ((DEBUG_ERROR, "UmiEsp: booting fnOS from read-only RAM FAT\n"));
        return LaunchProbe (Parent, Selected, Options, sizeof (Options), AuditLinuxHandoff, TRUE);
      }
      DEBUG ((DEBUG_ERROR, "UmiEsp: RAM filesystem lookup %r\n", Status));
    }
#endif
    Print (L"Umi physical ESP matches: %u\r\n", Matches);
    return Matches == 0 ? EFI_NOT_FOUND : EFI_NO_MAPPING;
  }

  Print (L"Umi physical ESP selected\r\n");
  DEBUG ((DEBUG_ERROR, "UmiEsp: selected UFS partition\n"));
  Status = LaunchProbe (Parent, Selected, Options, sizeof (Options), AuditLinuxHandoff, FALSE);
  DEBUG ((DEBUG_ERROR, "UmiEsp: launch returned %r\n", Status));
  return Status;
}

EFI_STATUS EFIAPI
PhysicalEspBootMain (EFI_HANDLE Parent, EFI_SYSTEM_TABLE *SystemTable)
{
  EFI_STATUS Status = BootPhysical (Parent);
#ifdef UMI_UFS_PROBE
  UMI_UFS_CONTROL_PROTOCOL *Control;
  STATIC EFI_GUID ControlGuid = UMI_UFS_CONTROL_GUID;
  if (!EFI_ERROR (gBS->LocateProtocol (&ControlGuid, NULL, (VOID **)&Control)) &&
      EFI_ERROR (Control->Stop ())) {
    DEBUG ((DEBUG_ERROR, "UmiEsp: cannot stop UFS DMA\n"));
    CpuDeadLoop ();
  }
#endif
  return Status;
}
