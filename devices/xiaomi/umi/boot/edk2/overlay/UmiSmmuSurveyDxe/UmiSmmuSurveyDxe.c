// SPDX-License-Identifier: GPL-2.0-only
// Read-only inspection of the Umi apps SMMU global registers.
#include <PiDxe.h>
#include <Library/DebugLib.h>
#include <Library/DxeServicesTableLib.h>
#include <Library/IoLib.h>
#include "UmiSmmuSurvey.h"

#define SMMU_BASE  0x15000000U
#define SMMU_PAGE  0x1000U
#define SMMU_SMR   0x800U
#define SMMU_S2CR  0xC00U

EFI_STATUS EFIAPI
UmiSmmuSurveyEntry (EFI_HANDLE ImageHandle, EFI_SYSTEM_TABLE *SystemTable)
{
  EFI_GCD_MEMORY_SPACE_DESCRIPTOR Desc;
  EFI_STATUS Status;
  UINT32 Id0, Id1, Cr0, Count, Index, Smr, S2cr, Matches, Active = 0;

  DEBUG ((DEBUG_ERROR, "UMI_SMMU_SURVEY begin\n"));
  Status = gDS->GetMemorySpaceDescriptor (SMMU_BASE, &Desc);
  if (EFI_ERROR (Status)) {
    goto Failed;
  }
  if (Desc.GcdMemoryType == EfiGcdMemoryTypeNonExistent) {
    Status = gDS->AddMemorySpace (EfiGcdMemoryTypeMemoryMappedIo, SMMU_BASE, SMMU_PAGE, EFI_MEMORY_UC);
    if (EFI_ERROR (Status)) {
      goto Failed;
    }
    Status = gDS->SetMemorySpaceAttributes (SMMU_BASE, SMMU_PAGE, EFI_MEMORY_UC);
    if (EFI_ERROR (Status)) {
      gDS->RemoveMemorySpace (SMMU_BASE, SMMU_PAGE);
      goto Failed;
    }
  } else if (Desc.GcdMemoryType != EfiGcdMemoryTypeMemoryMappedIo ||
             (Desc.Attributes & EFI_MEMORY_UC) == 0 || SMMU_BASE < Desc.BaseAddress ||
             SMMU_BASE - Desc.BaseAddress > Desc.Length ||
             SMMU_PAGE > Desc.Length - (SMMU_BASE - Desc.BaseAddress)) {
    Status = EFI_UNSUPPORTED;
    goto Failed;
  }

  Cr0 = MmioRead32 (SMMU_BASE);
  Id0 = MmioRead32 (SMMU_BASE + 0x20);
  Id1 = MmioRead32 (SMMU_BASE + 0x24);
  DEBUG ((DEBUG_ERROR, "UMI_SMMU_SURVEY CR0=%08x ID0=%08x ID1=%08x\n", Cr0, Id0, Id1));
  if (!UmiSurveyLayout (Id0, Cr0, &Count)) {
    Status = EFI_UNSUPPORTED;
    goto Failed;
  }
  for (Index = 0; Index < Count; Index++) {
    Smr = MmioRead32 (SMMU_BASE + SMMU_SMR + Index * 4);
    if ((Smr & 0x80000000U) == 0) {
      continue;
    }
    S2cr = MmioRead32 (SMMU_BASE + SMMU_S2CR + Index * 4);
    Matches = (UmiSurveyMatches (Smr, 0xE0) ? 1U : 0U) |
              (UmiSurveyMatches (Smr, 0x4E0) ? 2U : 0U);
    DEBUG ((DEBUG_ERROR, "UMI_SMMU_SURVEY slot=%u SMR=%08x S2CR=%08x UFS=%u\n",
            Index, Smr, S2cr, Matches));
    Active++;
  }
  DEBUG ((DEBUG_ERROR, "UMI_SMMU_SURVEY end groups=%u active=%u\n", Count, Active));
  return EFI_SUCCESS;

Failed:
  DEBUG ((DEBUG_ERROR, "UMI_SMMU_SURVEY incomplete status=%r\n", Status));
  return Status;
}
