// SPDX-License-Identifier: GPL-2.0-only
// The ABL initrd is the enclosing RAM disk. Linux gets its own via LoadFile2.
#include "LinuxBoot.h"
#include <Guid/Fdt.h>
#include <Library/BaseLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/FdtLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>

STATIC EFI_STATUS
ReadBound (VOID *Tree, INT32 Node, CONST CHAR8 *Name, UINT64 *Value)
{
  CONST VOID  *Data;
  INT32       Length;

  Data = FdtGetProp (Tree, Node, Name, &Length);
  if (Data == NULL) {
    return (Length == -FDT_ERR_NOTFOUND) ? EFI_NOT_FOUND : EFI_COMPROMISED_DATA;
  }

  if (Length == 8) {
    *Value = Fdt64ToCpu (ReadUnaligned64 (Data));
  } else if (Length == 4) {
    *Value = Fdt32ToCpu (ReadUnaligned32 (Data));
  } else {
    return EFI_COMPROMISED_DATA;
  }

  return EFI_SUCCESS;
}

EFI_STATUS
PublishLinuxTree (LINUX_TREE *Tree, BOOLEAN RequireOuter)
{
  EFI_STATUS  First, Last, Status;
  INT32       Node, Length;
  UINT32      Size;
  UINT64      Start, End;

  Status = EfiGetSystemConfigurationTable (&gFdtTableGuid, &Tree->Original);
  if (EFI_ERROR (Status) || (Tree->Original == NULL) || (FdtCheckHeader (Tree->Original) != 0)) {
    return EFI_COMPROMISED_DATA;
  }

  Size = FdtTotalSize (Tree->Original);
  if ((Size < 40) || (Size > SIZE_2MB)) {
    return EFI_BAD_BUFFER_SIZE;
  }

  Node = FdtPathOffset (Tree->Original, "/chosen");
  if (Node < 0) {
    return (!RequireOuter && (Node == -FDT_ERR_NOTFOUND)) ? EFI_SUCCESS : EFI_COMPROMISED_DATA;
  }

  First = ReadBound (Tree->Original, Node, "linux,initrd-start", &Start);
  Last  = ReadBound (Tree->Original, Node, "linux,initrd-end", &End);
  if (!RequireOuter && (First == EFI_NOT_FOUND) && (Last == EFI_NOT_FOUND)) {
    return EFI_SUCCESS;
  }

  if (EFI_ERROR (First) || EFI_ERROR (Last) || (End <= Start) || (End - Start != 80 * SIZE_1MB)) {
    return EFI_COMPROMISED_DATA;
  }

  Tree->Copy = AllocateCopyPool (Size, Tree->Original);
  if (Tree->Copy == NULL) {
    return EFI_OUT_OF_RESOURCES;
  }

  if ((FdtDelProp (Tree->Copy, Node, "linux,initrd-start") != 0) ||
      (FdtDelProp (Tree->Copy, Node, "linux,initrd-end") != 0) ||
      (FdtCheckHeader (Tree->Copy) != 0) ||
      (FdtGetProp (Tree->Copy, Node, "linux,initrd-start", &Length) != NULL) ||
      (Length != -FDT_ERR_NOTFOUND) ||
      (FdtGetProp (Tree->Copy, Node, "linux,initrd-end", &Length) != NULL) ||
      (Length != -FDT_ERR_NOTFOUND)) {
    Status = EFI_COMPROMISED_DATA;
  } else {
    Status = gBS->InstallConfigurationTable (&gFdtTableGuid, Tree->Copy);
  }

  if (EFI_ERROR (Status)) {
    FreePool (Tree->Copy);
    Tree->Copy = NULL;
  } else {
    Print (L"EFI_RAM2 removed outer FAT initrd bounds from Linux FDT copy\r\n");
  }

  return Status;
}

EFI_STATUS
RestoreLinuxTree (LINUX_TREE *Tree)
{
  EFI_STATUS  Status;

  if (Tree->Copy != NULL) {
    Status = gBS->InstallConfigurationTable (&gFdtTableGuid, Tree->Original);
    if (EFI_ERROR (Status)) {
      // Keep the published buffer alive if restoration fails.
      Print (L"EFI_RAM2 cannot restore original FDT\r\n");
      return Status;
    }

    FreePool (Tree->Copy);
    Tree->Copy = NULL;
  }

  return EFI_SUCCESS;
}
