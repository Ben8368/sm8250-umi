// SPDX-License-Identifier: GPL-2.0-only
// Identity DMA is an explicit experimental handoff contract. No SMMU is programmed here.
#include "UmiUfs.h"
#include <PiDxe.h>
#include <Library/BaseLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/CacheMaintenanceLib.h>
#include <Library/DxeServicesTableLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/UefiBootServicesTableLib.h>

typedef struct {
  LIST_ENTRY            Link;
  VOID                  *Address;
  UINTN                 Pages;
  UINT64                Attributes;
  UINTN                 References;
} UMI_DMA_BUFFER;

typedef struct {
  LIST_ENTRY            Link;
  UMI_DMA_BUFFER        *Buffer;
  VOID                  *Host;
  UINTN                 Bytes;
  EDKII_UFS_HOST_CONTROLLER_OPERATION Operation;
} UMI_DMA_MAPPING;

STATIC LIST_ENTRY mBuffers = INITIALIZE_LIST_HEAD_VARIABLE (mBuffers);
STATIC LIST_ENTRY mMappings = INITIALIZE_LIST_HEAD_VARIABLE (mMappings);

STATIC UMI_DMA_BUFFER *
FindBuffer (VOID *Address, UINTN Pages)
{
  LIST_ENTRY *Entry;
  for (Entry = GetFirstNode (&mBuffers); !IsNull (&mBuffers, Entry); Entry = GetNextNode (&mBuffers, Entry)) {
    UMI_DMA_BUFFER *Buffer = BASE_CR (Entry, UMI_DMA_BUFFER, Link);
    if (Buffer->Address == Address && Buffer->Pages == Pages) {
      return Buffer;
    }
  }
  return NULL;
}

EFI_STATUS EFIAPI
UmiUfsAllocateBuffer (EDKII_UFS_HOST_CONTROLLER_PROTOCOL *This, EFI_ALLOCATE_TYPE Type,
  EFI_MEMORY_TYPE MemoryType, UINTN Pages, VOID **Host, UINT64 Attributes)
{
  EFI_PHYSICAL_ADDRESS Memory;
  EFI_GCD_MEMORY_SPACE_DESCRIPTOR Desc;
  EFI_STATUS Status;
  UMI_DMA_BUFFER *Buffer;
  UINTN Size;

  if (This == NULL || Host == NULL || Pages == 0 || Pages > MAX_UINTN / EFI_PAGE_SIZE ||
      Type != AllocateAnyPages || MemoryType != EfiBootServicesData || Attributes != 0) {
    return EFI_INVALID_PARAMETER;
  }
  *Host = NULL;
  Size = EFI_PAGES_TO_SIZE (Pages);
  Buffer = AllocateZeroPool (sizeof (*Buffer));
  if (Buffer == NULL) {
    return EFI_OUT_OF_RESOURCES;
  }
  // Keep all descriptors and data within the address range of a 32-bit HBA.
  Memory = MAX_UINT32;
  Status = gBS->AllocatePages (AllocateMaxAddress, MemoryType, Pages, &Memory);
  if (EFI_ERROR (Status)) {
    FreePool (Buffer);
    return Status;
  }
  Status = gDS->GetMemorySpaceDescriptor (Memory, &Desc);
  if (EFI_ERROR (Status) || (Desc.Capabilities & EFI_MEMORY_UC) == 0 ||
      Memory < Desc.BaseAddress || Memory - Desc.BaseAddress > Desc.Length ||
      Size > Desc.Length - (Memory - Desc.BaseAddress)) {
    Status = EFI_UNSUPPORTED;
    goto FreePages;
  }
  // Remove dirty cache lines before changing the CPU mapping to uncached.
  WriteBackInvalidateDataCacheRange ((VOID *)(UINTN)Memory, Size);
  Status = gDS->SetMemorySpaceAttributes (Memory, Size,
             (Desc.Attributes & ~(EFI_MEMORY_UC | EFI_MEMORY_WC | EFI_MEMORY_WT |
                                  EFI_MEMORY_WB | EFI_MEMORY_UCE)) | EFI_MEMORY_UC);
  if (EFI_ERROR (Status)) {
    goto FreePages;
  }
  Buffer->Address = (VOID *)(UINTN)Memory;
  Buffer->Pages = Pages;
  Buffer->Attributes = Desc.Attributes;
  InsertTailList (&mBuffers, &Buffer->Link);
  ZeroMem (Buffer->Address, Size);
  *Host = Buffer->Address;
  return EFI_SUCCESS;

FreePages:
  gBS->FreePages (Memory, Pages);
  FreePool (Buffer);
  return Status;
}

EFI_STATUS EFIAPI
UmiUfsFreeBuffer (EDKII_UFS_HOST_CONTROLLER_PROTOCOL *This, UINTN Pages, VOID *Host)
{
  UMI_DMA_BUFFER *Buffer;
  EFI_STATUS Status;
  if (This == NULL || Host == NULL || (Buffer = FindBuffer (Host, Pages)) == NULL) {
    return EFI_INVALID_PARAMETER;
  }
  if (Buffer->References != 0) {
    return EFI_ACCESS_DENIED;
  }
  MemoryFence ();
  Status = gDS->SetMemorySpaceAttributes ((UINTN)Host, EFI_PAGES_TO_SIZE (Pages), Buffer->Attributes);
  if (EFI_ERROR (Status)) {
    return Status;
  }
  RemoveEntryList (&Buffer->Link);
  Status = gBS->FreePages ((UINTN)Host, Pages);
  FreePool (Buffer);
  return Status;
}

EFI_STATUS EFIAPI
UmiUfsMap (EDKII_UFS_HOST_CONTROLLER_PROTOCOL *This, EDKII_UFS_HOST_CONTROLLER_OPERATION Operation,
  VOID *Host, UINTN *Bytes, EFI_PHYSICAL_ADDRESS *Device, VOID **Mapping)
{
  UMI_DMA_MAPPING *Map;
  UMI_DMA_BUFFER *Buffer;
  VOID *Address;
  UINTN Pages;
  EFI_STATUS Status;
  if (This == NULL || Host == NULL || Bytes == NULL || *Bytes == 0 || Device == NULL ||
      Mapping == NULL || (UINTN)Operation >= EdkiiUfsHcOperationMaximum || *Bytes > MAX_UINTN - EFI_PAGE_MASK) {
    return EFI_INVALID_PARAMETER;
  }
  *Mapping = NULL;
  Map = AllocateZeroPool (sizeof (*Map));
  if (Map == NULL) {
    return EFI_OUT_OF_RESOURCES;
  }
  if (Operation == EdkiiUfsHcOperationBusMasterCommonBuffer) {
    LIST_ENTRY *Entry;
    Buffer = NULL;
    for (Entry = GetFirstNode (&mBuffers); !IsNull (&mBuffers, Entry); Entry = GetNextNode (&mBuffers, Entry)) {
      UMI_DMA_BUFFER *Candidate = BASE_CR (Entry, UMI_DMA_BUFFER, Link);
      UINTN Offset = (UINTN)Host - (UINTN)Candidate->Address;
      if ((UINTN)Host >= (UINTN)Candidate->Address && Offset < EFI_PAGES_TO_SIZE (Candidate->Pages) &&
          *Bytes <= EFI_PAGES_TO_SIZE (Candidate->Pages) - Offset) {
        Buffer = Candidate;
        break;
      }
    }
    if (Buffer == NULL) {
      FreePool (Map);
      return EFI_UNSUPPORTED;
    }
    Address = Host;
  } else {
    Pages = EFI_SIZE_TO_PAGES (*Bytes);
    Status = UmiUfsAllocateBuffer (This, AllocateAnyPages, EfiBootServicesData, Pages, &Address, 0);
    if (EFI_ERROR (Status)) {
      FreePool (Map);
      return Status;
    }
    Buffer = FindBuffer (Address, Pages);
    if (Operation == EdkiiUfsHcOperationBusMasterRead) {
      CopyMem (Address, Host, *Bytes);
    }
  }
  Buffer->References++;
  Map->Buffer = Buffer;
  Map->Host = Host;
  Map->Bytes = *Bytes;
  Map->Operation = Operation;
  InsertTailList (&mMappings, &Map->Link);
  MemoryFence ();
  *Device = (UINTN)Address;
  *Mapping = Map;
  return EFI_SUCCESS;
}

EFI_STATUS EFIAPI
UmiUfsUnmap (EDKII_UFS_HOST_CONTROLLER_PROTOCOL *This, VOID *Mapping)
{
  LIST_ENTRY *Entry;
  UMI_DMA_MAPPING *Map;
  UMI_DMA_BUFFER *Buffer;
  if (This == NULL || Mapping == NULL) {
    return EFI_INVALID_PARAMETER;
  }
  for (Entry = GetFirstNode (&mMappings); !IsNull (&mMappings, Entry); Entry = GetNextNode (&mMappings, Entry)) {
    Map = BASE_CR (Entry, UMI_DMA_MAPPING, Link);
    if (Map == Mapping) {
      MemoryFence ();
      Buffer = Map->Buffer;
      if (Map->Operation == EdkiiUfsHcOperationBusMasterWrite) {
        CopyMem (Map->Host, Buffer->Address, Map->Bytes);
      }
      Buffer->References--;
      RemoveEntryList (Entry);
      if (Map->Operation != EdkiiUfsHcOperationBusMasterCommonBuffer) {
        EFI_STATUS Status = UmiUfsFreeBuffer (This, Buffer->Pages, Buffer->Address);
        FreePool (Map);
        return Status;
      }
      FreePool (Map);
      return EFI_SUCCESS;
    }
  }
  return EFI_INVALID_PARAMETER;
}
