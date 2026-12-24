// SPDX-License-Identifier: GPL-2.0-only
// Read-only inspection of the Umi apps SMMU global registers.
#include <PiDxe.h>
#include <Library/BaseLib.h>
#include <Library/DebugLib.h>
#include <Library/DxeServicesTableLib.h>
#include <Library/IoLib.h>
#include "UmiSmmuSurvey.h"

#define SMMU_BASE  0x15000000U
#define SMMU_PAGE  0x1000U
#define SMMU_SMR   0x800U
#define SMMU_S2CR  0xC00U

// CRC input is a sequence of little-endian UINT32s on Umi. Both copies
// describe one snapshot, even when a stream changes during debug output.
STATIC VOID
PrintSurvey (UINT32 *Words, UINT32 Length, UINT32 Copy)
{
  UINT32 Offset, Smr, Matches;

  DEBUG ((DEBUG_ERROR, "UMI_SMMU_SURVEY v2.%u begin\n", Copy));
  DEBUG ((DEBUG_ERROR, "UMI_SMMU_SURVEY v2.%u CR0=%08x ID0=%08x ID1=%08x\n",
          Copy, Words[0], Words[1], Words[2]));
  for (Offset = 3; Offset < Length; Offset += 3) {
    Smr = Words[Offset + 1];
    Matches = (UmiSurveyMatches (Smr, 0xE0) ? 1U : 0U) |
              (UmiSurveyMatches (Smr, 0x4E0) ? 2U : 0U);
    DEBUG ((DEBUG_ERROR, "UMI_SMMU_SURVEY v2.%u slot=%u SMR=%08x S2CR=%08x UFS=%u\n",
            Copy, Words[Offset], Smr, Words[Offset + 2], Matches));
  }
  DEBUG ((DEBUG_ERROR, "UMI_SMMU_SURVEY v2.%u end groups=%u active=%u crc32=%08x\n",
          Copy, Words[1] & 0xFFU, Length / 3 - 1, CalculateCrc32 (Words, Length * sizeof (UINT32))));
}

EFI_STATUS EFIAPI
UmiSmmuSurveyEntry (EFI_HANDLE ImageHandle, EFI_SYSTEM_TABLE *SystemTable)
{
  EFI_GCD_MEMORY_SPACE_DESCRIPTOR Desc;
  EFI_STATUS Status;
  UINT32 Words[3 + 3 * UMI_SURVEY_MAX_GROUPS];
  UINT32 Count, Index, Smr, Length = 3;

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

  Words[0] = MmioRead32 (SMMU_BASE);
  Words[1] = MmioRead32 (SMMU_BASE + 0x20);
  Words[2] = MmioRead32 (SMMU_BASE + 0x24);
  if (!UmiSurveyLayout (Words[1], Words[0], &Count)) {
    DEBUG ((DEBUG_ERROR, "UMI_SMMU_SURVEY unsupported CR0=%08x ID0=%08x ID1=%08x\n",
            Words[0], Words[1], Words[2]));
    Status = EFI_UNSUPPORTED;
    goto Failed;
  }
  for (Index = 0; Index < Count; Index++) {
    Smr = MmioRead32 (SMMU_BASE + SMMU_SMR + Index * 4);
    if ((Smr & 0x80000000U) == 0) {
      continue;
    }
    Words[Length++] = Index;
    Words[Length++] = Smr;
    Words[Length++] = MmioRead32 (SMMU_BASE + SMMU_S2CR + Index * 4);
  }
  PrintSurvey (Words, Length, 1);
  PrintSurvey (Words, Length, 2);
  return EFI_SUCCESS;

Failed:
  DEBUG ((DEBUG_ERROR, "UMI_SMMU_SURVEY incomplete status=%r\n", Status));
  return Status;
}
