// SPDX-License-Identifier: GPL-2.0-only
// Temporarily route only the Umi UFS streams through MMU-500 bypass.
#include "UmiUfs.h"
#include "UmiUfsSmmu.h"
#include "UmiUfsPlatformPolicy.h"
#include <PiDxe.h>
#include <Library/DebugLib.h>
#include <Library/BaseLib.h>
#include <Library/DxeServicesTableLib.h>
#include <Library/IoLib.h>

#define SMMU_BASE  0x15000000U
#define SMMU_SIZE  0x1000U
#define SMMU_ID0   0x20U
#define SMMU_ID1   0x24U
#define SMMU_ID2   0x28U
#define SMMU_SMR   0x800U
#define SMMU_S2CR  0xC00U
#define SMMU_CBA2R 0x800U
#define SMMU_WINDOW_SIZE 0x100000U
#define SMMU_PAGE_SIZE 0x1000U

STATIC struct {
  UINT32 Index;
  UINT32 Smr;
  UINT32 S2cr;
} mRoutes[2];
STATIC UINTN mRouteCount;
STATIC BOOLEAN mQcomQuirk;
STATIC BOOLEAN mContextPrepared;
STATIC UINTN mSctlrAddress;
STATIC UINT32 mOriginalSctlr;
STATIC UINTN mCbarAddress;
STATIC UINT32 mOriginalCbar;

// Map only the register page being accessed.
STATIC BOOLEAN
UmiUfsMapSmmuPage (UINTN Address)
{
  EFI_GCD_MEMORY_SPACE_DESCRIPTOR Desc;
  EFI_STATUS Status;
  Status = gDS->GetMemorySpaceDescriptor (Address, &Desc);
  if (EFI_ERROR (Status)) {
    return FALSE;
  }
  if (Desc.GcdMemoryType == EfiGcdMemoryTypeNonExistent) {
    Status = gDS->AddMemorySpace (EfiGcdMemoryTypeMemoryMappedIo, Address, SMMU_PAGE_SIZE, EFI_MEMORY_UC);
    if (EFI_ERROR (Status)) {
      return FALSE;
    }
    Status = gDS->SetMemorySpaceAttributes (Address, SMMU_PAGE_SIZE, EFI_MEMORY_UC);
    if (EFI_ERROR (Status)) {
      gDS->RemoveMemorySpace (Address, SMMU_PAGE_SIZE);
      return FALSE;
    }
    return TRUE;
  }
  return Desc.GcdMemoryType == EfiGcdMemoryTypeMemoryMappedIo &&
         (Desc.Attributes & EFI_MEMORY_UC) != 0 && Address >= Desc.BaseAddress &&
         Address - Desc.BaseAddress <= Desc.Length &&
         SMMU_PAGE_SIZE <= Desc.Length - (Address - Desc.BaseAddress);
}

// Qualcomm firmware may replace BYPASS with FAULT. Linux's workaround uses
// a reserved stage-1 context with translation disabled. The platform must
// explicitly reserve the bank before this driver may change its CBAR.
STATIC BOOLEAN
UmiUfsPrepareContext (UINT32 Id, UINT32 Count)
{
  UINT32 Id1, Bank = UMI_UFS_RESERVED_CONTEXT_BANK, Banks, S2Banks, Pages, Index, Smr, S2cr;
  UINT32 Sctlr, Cbar, Cba2r;
  UINTN CbAddress, CbarAddress;
  Id1 = MmioRead32 (SMMU_BASE + SMMU_ID1);
  DEBUG ((DEBUG_ERROR, "UmiUfs: Qualcomm context policy bank=%u ID1=%08x\n", Bank, Id1));
  if (Bank == 0xFFFFFFFFU || Count > 128 || (Id & (1U << 30)) == 0) {
    return FALSE;
  }
  Banks = Id1 & 0xFF;
  S2Banks = (Id1 >> 16) & 0xFF;
  Pages = 2U << ((Id1 >> 28) & 7);
  // This implementation supports the 4 KiB register layout only.
  if ((Id1 & (1U << 31)) != 0 || S2Banks > Banks || Bank < S2Banks || Bank >= Banks ||
      Pages + Bank >= SMMU_WINDOW_SIZE / SMMU_PAGE_SIZE) {
    DEBUG ((DEBUG_ERROR, "UmiUfs: invalid reserved context bank %u ID1=%08x\n", Bank, Id1));
    return FALSE;
  }
  for (Index = 0; Index < Count; Index++) {
    Smr = MmioRead32 (SMMU_BASE + SMMU_SMR + Index * 4);
    S2cr = MmioRead32 (SMMU_BASE + SMMU_S2CR + Index * 4);
    if ((Smr & 0x80000000U) != 0 && (S2cr & 0x30000U) == 0 && (S2cr & 0xFFU) == Bank) {
      DEBUG ((DEBUG_ERROR, "UmiUfs: reserved context bank %u is referenced\n", Bank));
      return FALSE;
    }
  }
  CbAddress = SMMU_BASE + (Pages + Bank) * SMMU_PAGE_SIZE;
  CbarAddress = SMMU_BASE + SMMU_PAGE_SIZE + Bank * 4;
  if (!UmiUfsMapSmmuPage (SMMU_BASE + SMMU_PAGE_SIZE) || !UmiUfsMapSmmuPage (CbAddress)) {
    return FALSE;
  }
  Sctlr = MmioRead32 (CbAddress);
  Cbar = MmioRead32 (CbarAddress);
  Cba2r = MmioRead32 (SMMU_BASE + SMMU_PAGE_SIZE + SMMU_CBA2R + Bank * 4);
  DEBUG ((DEBUG_ERROR, "UmiUfs: bank %u SCTLR=%08x CBAR=%08x CBA2R=%08x ID2=%08x\n",
          Bank, Sctlr, Cbar, Cba2r, MmioRead32 (SMMU_BASE + SMMU_ID2)));
  // Reject enabled translation before saving or modifying the bank. Other
  // firmware bits can remain set with SCTLR.M clear.
  if ((Sctlr & BIT0) != 0) {
    DEBUG ((DEBUG_ERROR, "UmiUfs: context bank %u translation enabled SCTLR=%08x\n", Bank, Sctlr));
    return FALSE;
  }
  if (!UmiSmmuBankLooksIdle (Cbar)) {
    DEBUG ((DEBUG_ERROR, "UmiUfs: reserved context bank %u CBAR does not look idle\n", Bank));
    return FALSE;
  }
  mSctlrAddress = CbAddress;
  mCbarAddress = CbarAddress;
  mOriginalSctlr = Sctlr;
  mOriginalCbar = Cbar;
  mContextPrepared = TRUE;
  // Linux's Qualcomm SMMU workaround disables the reserved bank before
  // switching it to stage-1 translation with stage-2 bypass.
  MmioWrite32 (mSctlrAddress, 0);
  MemoryFence ();
  if (MmioRead32 (mSctlrAddress) != 0) {
    DEBUG ((DEBUG_ERROR, "UmiUfs: context bank %u SCTLR disable failed SCTLR=%08x\n",
            Bank, MmioRead32 (mSctlrAddress)));
    return FALSE;
  }
  MmioWrite32 (mCbarAddress, 0x10000U);
  MemoryFence ();
  if (MmioRead32 (mCbarAddress) != 0x10000U) {
    DEBUG ((DEBUG_ERROR, "UmiUfs: context bank %u CBAR write failed CBAR=%08x\n",
            Bank, MmioRead32 (mCbarAddress)));
    return FALSE;
  }
  DEBUG ((DEBUG_ERROR, "UmiUfs: prepared reserved context bank %u\n", Bank));
  return TRUE;
}

BOOLEAN
UmiUfsReleaseIdentity (VOID)
{
  BOOLEAN Restored = TRUE;

  while (mRouteCount != 0) {
    UINT32 Index = mRoutes[--mRouteCount].Index;
    UINT32 Original = mRoutes[mRouteCount].S2cr;
    UINT32 RestoredS2cr;
    BOOLEAN Substituted = FALSE;
    // Disable the temporary match before restoring the original routing.
    MmioWrite32 (SMMU_BASE + SMMU_SMR + Index * 4, mRoutes[mRouteCount].Smr);
    MemoryFence ();
    MmioWrite32 (SMMU_BASE + SMMU_S2CR + Index * 4, Original);
    MemoryFence ();
    if (mQcomQuirk && (Original & 0x30000U) == 0x20000U &&
        MmioRead32 (SMMU_BASE + SMMU_S2CR + Index * 4) != Original) {
      // Quirky firmware may ignore FAULT writes. BYPASS with CBNDX=0xff
      // requests the firmware's FAULT substitute.
      MmioWrite32 (SMMU_BASE + SMMU_S2CR + Index * 4, (Original & ~0x300FFU) | 0x100FFU);
      MemoryFence ();
      Substituted = TRUE;
    }
    RestoredS2cr = MmioRead32 (SMMU_BASE + SMMU_S2CR + Index * 4);
    // The substitute may keep CBNDX bits; a FAULT route ignores CBNDX.
    if (MmioRead32 (SMMU_BASE + SMMU_SMR + Index * 4) != mRoutes[mRouteCount].Smr ||
        (Substituted ? (RestoredS2cr & 0x30000U) : RestoredS2cr) !=
        (Substituted ? (Original & 0x30000U) : Original)) {
      DEBUG ((DEBUG_ERROR, "UmiUfs: SMMU route restoration failed index=%u SMR=%08x S2CR=%08x\n",
              Index, MmioRead32 (SMMU_BASE + SMMU_SMR + Index * 4), RestoredS2cr));
      Restored = FALSE;
    }
  }
  if (mContextPrepared) {
    UINT32 RestoredCbar;
    MmioWrite32 (mSctlrAddress, 0);
    MemoryFence ();
    MmioWrite32 (mCbarAddress, mOriginalCbar);
    MemoryFence ();
    RestoredCbar = MmioRead32 (mCbarAddress);
    if (RestoredCbar != mOriginalCbar) {
      if (mOriginalCbar == 0 && RestoredCbar == 0x10000U) {
        // Firmware may keep the Linux-compatible bypass configuration. Leave
        // SCTLR disabled; the Qualcomm Linux driver programs the same state.
        DEBUG ((DEBUG_ERROR, "UmiUfs: reserved context bank left at bypass CBAR=%08x SCTLR=0\n",
                RestoredCbar));
      } else {
        DEBUG ((DEBUG_ERROR, "UmiUfs: context restoration failed CBAR=%08x expected=%08x\n",
                RestoredCbar, mOriginalCbar));
        Restored = FALSE;
      }
    } else {
      MmioWrite32 (mSctlrAddress, mOriginalSctlr);
      MemoryFence ();
      if (MmioRead32 (mSctlrAddress) != mOriginalSctlr) {
        DEBUG ((DEBUG_ERROR, "UmiUfs: context restoration failed SCTLR=%08x expected=%08x\n",
                MmioRead32 (mSctlrAddress), mOriginalSctlr));
        Restored = FALSE;
      }
    }
    mContextPrepared = FALSE;
  }
  mQcomQuirk = FALSE;
  return Restored;
}

BOOLEAN
UmiUfsAcquireIdentity (VOID)
{
  EFI_GCD_MEMORY_SPACE_DESCRIPTOR Desc;
  EFI_STATUS Status;
  UINT32 Id, Control, Count, Index, Smr, S2cr, Sid, Matches, FreeIndex;
  UINT32 Bank = UMI_UFS_RESERVED_CONTEXT_BANK & 0xFFU;
  STATIC CONST UINT32 Sids[] = { 0xE0, 0x4E0 };

  if (mRouteCount != 0) {
    return TRUE;
  }

  Status = gDS->GetMemorySpaceDescriptor (SMMU_BASE, &Desc);
  if (EFI_ERROR (Status)) {
    return FALSE;
  }
  if (Desc.GcdMemoryType == EfiGcdMemoryTypeNonExistent) {
    Status = gDS->AddMemorySpace (EfiGcdMemoryTypeMemoryMappedIo, SMMU_BASE, SMMU_SIZE, EFI_MEMORY_UC);
    if (EFI_ERROR (Status)) {
      return FALSE;
    }
    Status = gDS->SetMemorySpaceAttributes (SMMU_BASE, SMMU_SIZE, EFI_MEMORY_UC);
    if (EFI_ERROR (Status)) {
      gDS->RemoveMemorySpace (SMMU_BASE, SMMU_SIZE);
      return FALSE;
    }
  } else if (Desc.GcdMemoryType != EfiGcdMemoryTypeMemoryMappedIo ||
             (Desc.Attributes & EFI_MEMORY_UC) == 0 || SMMU_BASE < Desc.BaseAddress ||
             SMMU_BASE - Desc.BaseAddress > Desc.Length || SMMU_SIZE > Desc.Length - (SMMU_BASE - Desc.BaseAddress)) {
    return FALSE;
  }
  Id = MmioRead32 (SMMU_BASE + SMMU_ID0);
  Control = MmioRead32 (SMMU_BASE);
  Count = Id & 0xFF;
  DEBUG ((DEBUG_ERROR, "UmiUfs: SMMU ID0=%08x CR0=%08x\n", Id, Control));
  // Require stream matching and an enabled client in non-extended-ID mode.
  if (Id == MAX_UINT32 || (Id & (1U << 27)) == 0 || (Control & 9) != 0 || Count == 0 || Count > 128) {
    return FALSE;
  }
  for (Sid = 0; Sid < sizeof (Sids) / sizeof (Sids[0]); Sid++) {
    Matches = 0;
    FreeIndex = Count;
    for (Index = 0; Index < Count; Index++) {
      Smr = MmioRead32 (SMMU_BASE + SMMU_SMR + Index * 4);
      if ((Smr & 0x80000000U) == 0 && FreeIndex == Count) {
        FreeIndex = Index;
      }
      if (UmiSmmuMatches (Smr, Sids[Sid])) {
        S2cr = MmioRead32 (SMMU_BASE + SMMU_S2CR + Index * 4);
        DEBUG ((DEBUG_ERROR, "UmiUfs: SID=%x SMR=%08x S2CR=%08x\n", Sids[Sid], Smr, S2cr));
        if (!UmiSmmuBypass (S2cr)) {
          goto Failed;
        }
        Matches++;
      }
    }
    if (Matches > 1 || (Matches == 0 && FreeIndex == Count)) {
      DEBUG ((DEBUG_ERROR, "UmiUfs: SID=%x has %u matches or no free slot\n", Sids[Sid], Matches));
      goto Failed;
    }
    if (Matches == 0) {
      Index = FreeIndex;
      mRoutes[mRouteCount].Index = Index;
      mRoutes[mRouteCount].Smr = MmioRead32 (SMMU_BASE + SMMU_SMR + Index * 4);
      mRoutes[mRouteCount].S2cr = MmioRead32 (SMMU_BASE + SMMU_S2CR + Index * 4);
      mRouteCount++;
      if (!mQcomQuirk) {
        S2cr = (mRoutes[mRouteCount - 1].S2cr & ~0x30000U) | 0x10000U;
        MmioWrite32 (SMMU_BASE + SMMU_S2CR + Index * 4, S2cr);
        MemoryFence ();
        S2cr = MmioRead32 (SMMU_BASE + SMMU_S2CR + Index * 4);
        if (!UmiSmmuBypass (S2cr)) {
          DEBUG ((DEBUG_ERROR, "UmiUfs: SID=%x slot=%u bypass rejected S2CR=%08x\n",
                  Sids[Sid], Index, S2cr));
          if ((S2cr & 0x30000U) != 0x20000U) {
            goto Failed;
          }
          mQcomQuirk = TRUE;
          if (!UmiUfsPrepareContext (Id, Count)) {
            goto Failed;
          }
        }
      }
      if (mQcomQuirk) {
        S2cr = (mRoutes[mRouteCount - 1].S2cr & ~0x30300FFU) | Bank;
        MmioWrite32 (SMMU_BASE + SMMU_S2CR + Index * 4, S2cr);
        MemoryFence ();
        S2cr = MmioRead32 (SMMU_BASE + SMMU_S2CR + Index * 4);
        if ((S2cr & 0x30300FFU) != Bank) {
          DEBUG ((DEBUG_ERROR, "UmiUfs: translated bypass rejected S2CR=%08x\n", S2cr));
          goto Failed;
        }
      }
      MmioWrite32 (SMMU_BASE + SMMU_SMR + Index * 4, 0x80000000U | Sids[Sid]);
      MemoryFence ();
      Smr = MmioRead32 (SMMU_BASE + SMMU_SMR + Index * 4);
      S2cr = MmioRead32 (SMMU_BASE + SMMU_S2CR + Index * 4);
      if (Smr != (0x80000000U | Sids[Sid]) ||
          (mQcomQuirk ? (S2cr & 0x30300FFU) != Bank : !UmiSmmuBypass (S2cr))) {
        DEBUG ((DEBUG_ERROR, "UmiUfs: SID=%x slot=%u route rejected SMR=%08x S2CR=%08x\n",
                Sids[Sid], Index, Smr, S2cr));
        goto Failed;
      }
      DEBUG ((DEBUG_ERROR, "UmiUfs: SID=%x temporary bypass slot %u\n", Sids[Sid], Index));
    }
  }
  return TRUE;

Failed:
  UmiUfsReleaseIdentity ();
  return FALSE;
}
