// SPDX-License-Identifier: GPL-2.0-only
#include "UmiUfsDma.c"
#include "UmiUfsDxe.c"
#include "UmiUfsSmmu.c"
#include "UmiUfsReadOnly.h"
#include "UmiSmmuSurvey.h"
#include <stdio.h>

static UINT32 Registers[UMI_UFS_SIZE / 4];
static UINT32 SmmuRegisters[SMMU_WINDOW_SIZE / 4];
static unsigned Writes, Stuck, Lane, UicFailure, RejectRoute, RejectBypass, MatchEnables;
static unsigned QcomQuirk, RetainCbndx, RejectTranslated, RejectCbar, RejectSecondRoute, RejectSctlr;
static unsigned StuckCbar, ContextWrites;
static unsigned StuckTransferList;
static UINTN StuckCbarAddress = SMMU_BASE + SMMU_PAGE_SIZE + 12;
EFI_GUID gEfiDevicePathProtocolGuid, gEdkiiUfsHcPlatformProtocolGuid, gEdkiiUfsHostControllerProtocolGuid;
UINT8 MmioRead8(UINTN a) { return (UINT8)(Registers[(a - UMI_UFS_BASE) / 4] >> (((a - UMI_UFS_BASE) % 4) * 8)); }
uint16_t MmioRead16(UINTN a) { return (uint16_t)(MmioRead8(a) | (MmioRead8(a + 1) << 8)); }
UINT32 MmioRead32(UINTN a) {
  return a >= SMMU_BASE && a < SMMU_BASE + SMMU_WINDOW_SIZE ? SmmuRegisters[(a - SMMU_BASE) / 4] : Registers[(a - UMI_UFS_BASE) / 4];
}
UINT64 MmioRead64(UINTN a) { return MmioRead32(a) | ((UINT64)MmioRead32(a + 4) << 32); }
VOID MmioWrite8(UINTN a, UINT8 v) { (void)a; (void)v; Writes++; }
VOID MmioWrite16(UINTN a, uint16_t v) { (void)a; (void)v; Writes++; }
VOID MmioWrite32(UINTN a, UINT32 v) {
  if (a >= SMMU_BASE && a < SMMU_BASE + SMMU_WINDOW_SIZE) {
    if (a == SMMU_BASE + (4 + 3) * SMMU_PAGE_SIZE || a == SMMU_BASE + SMMU_PAGE_SIZE + 12) {
      ContextWrites++;
    }
    if (a >= SMMU_BASE + SMMU_SMR && a < SMMU_BASE + SMMU_S2CR && (v & 0x80000000U)) MatchEnables++;
    if (RejectSecondRoute && a == SMMU_BASE + SMMU_SMR + 4 && (v & 0x80000000U)) return;
    if (RejectCbar && a == SMMU_BASE + SMMU_PAGE_SIZE + 12 && v == 0x10000U) return;
    if (StuckCbar && a == StuckCbarAddress && v == 0) return;
    if (RejectSctlr && a == SMMU_BASE + (4 + 3) * SMMU_PAGE_SIZE && v == 0) return;
    if (a >= SMMU_BASE + SMMU_S2CR && a < SMMU_BASE + SMMU_SIZE) {
      if (RejectBypass && (v & 0x30000U) == 0x10000U) return;
      if (QcomQuirk && (v & 0x30000U) == 0x20000U) return;
      if (QcomQuirk && (v & 0x30000U) == 0x10000U) v = RetainCbndx ? ((v & ~0x30000U) | 0x20000U) : 0x20000U;
      else if (RejectTranslated && (v & 0x30000U) == 0) return;
    }
    if (!(RejectRoute && a == SMMU_BASE + SMMU_SMR && (v & 0x80000000U))) {
      SmmuRegisters[(a - SMMU_BASE) / 4] = v;
    }
    return;
  }
  if (!Stuck && !(StuckTransferList && a == UMI_UFS_BASE + UTRLRSR)) {
    Registers[(a - UMI_UFS_BASE) / 4] = v;
  }
  Writes++;
}
VOID MmioWrite64(UINTN a, UINT64 v) { (void)a; (void)v; Writes++; }
VOID MicroSecondDelay(UINTN n) { (void)n; }
VOID SetDevicePathNodeLength(EFI_DEVICE_PATH_PROTOCOL *p, UINTN n) { p->Length[0] = n; p->Length[1] = n >> 8; }
VOID SetDevicePathEndNode(EFI_DEVICE_PATH_PROTOCOL *p) { memset(p, 0, sizeof(*p)); }
static EFI_STATUS Allocate(int t, int m, UINTN n, EFI_PHYSICAL_ADDRESS *p) {
  (void)t; (void)m; (void)n; (void)p; return EFI_OUT_OF_RESOURCES;
}
static EFI_STATUS Release(EFI_PHYSICAL_ADDRESS p, UINTN n) { (void)p; (void)n; return EFI_SUCCESS; }
static EFI_STATUS Install(VOID **h, ...) { (void)h; return EFI_SUCCESS; }
static EFI_STATUS Create(UINT32 type, UINTN tpl, VOID (*notify)(VOID *, VOID *), VOID *context, VOID **event) {
  (void)type; (void)tpl; (void)notify; (void)context; *event = (VOID *)1; return EFI_SUCCESS;
}
static EFI_STATUS Close(VOID *event) { (void)event; return EFI_SUCCESS; }
static EFI_STATUS Describe(EFI_PHYSICAL_ADDRESS p, EFI_GCD_MEMORY_SPACE_DESCRIPTOR *d) {
  memset(d, 0, sizeof(*d));
  if (p == SMMU_BASE) {
    d->GcdMemoryType = EfiGcdMemoryTypeMemoryMappedIo;
    d->BaseAddress = SMMU_BASE; d->Length = SMMU_SIZE; d->Attributes = EFI_MEMORY_UC;
  }
  return EFI_SUCCESS;
}
static EFI_STATUS Attributes(EFI_PHYSICAL_ADDRESS p, UINT64 n, UINT64 a) { (void)p; (void)n; (void)a; return EFI_SUCCESS; }
static EFI_STATUS Add(int t, EFI_PHYSICAL_ADDRESS p, UINT64 n, UINT64 a) { (void)t; (void)p; (void)n; (void)a; return EFI_SUCCESS; }
static EFI_STATUS Remove(EFI_PHYSICAL_ADDRESS p, UINT64 n) { (void)p; (void)n; return EFI_SUCCESS; }
static HOST_BOOT_SERVICES Boot = { Allocate, Release, Install, Create, Close };
static HOST_DXE_SERVICES Dxe = { Describe, Attributes, Add, Remove };
HOST_BOOT_SERVICES *gBS = &Boot;
HOST_DXE_SERVICES *gDS = &Dxe;
static EFI_STATUS Uic(EDKII_UFS_HC_DRIVER_INTERFACE *i, EDKII_UIC_COMMAND *c) {
  (void)i;
  assert(c->Opcode == 1 && c->Arg1 == (0x1561U << 16));
  c->Arg3 = Lane;
  return UicFailure ? EFI_DEVICE_ERROR : EFI_SUCCESS;
}
#if UMI_UFS_RESERVED_CONTEXT_BANK != 3
// Model the visible Umi geometry. A host test cannot establish ownership.
static void test_bank73_handoff(void) {
  UINT32 *smr = &SmmuRegisters[SMMU_SMR / 4];
  UINT32 *s2cr = &SmmuRegisters[SMMU_S2CR / 4];
  UINT32 *cbar = &SmmuRegisters[SMMU_PAGE_SIZE / 4 + 73];
  UINT32 *sctlr = &SmmuRegisters[(128 + 73) * SMMU_PAGE_SIZE / 4];
  memset(SmmuRegisters, 0, sizeof(SmmuRegisters));
  SmmuRegisters[SMMU_ID0 / 4] = 0x4C017E57U;
  SmmuRegisters[SMMU_ID1 / 4] = 0x6000004AU;
  SmmuRegisters[SMMU_ID2 / 4] = 0x5111U;
  smr[4] = 0x84020820U;
  s2cr[4] = 4;
  s2cr[0] = s2cr[1] = 0x20000U;
  *sctlr = 0x1839A710U;
  QcomQuirk = 1;
#if UMI_UFS_RESERVED_CONTEXT_BANK == 73
  // A non-UFS translation in the last slot must veto adoption as well.
  smr[86] = 0x800004A0U;
  s2cr[86] = 73;
  assert(!UmiUfsAcquireIdentity() && !mContextPrepared && !mRouteCount);
  assert(*sctlr == 0x1839A710U && *cbar == 0 && smr[86] == 0x800004A0U && s2cr[86] == 73);
  smr[86] = s2cr[86] = 0;
  StuckCbarAddress = SMMU_BASE + SMMU_PAGE_SIZE + 73 * 4;
  for (StuckCbar = 0; StuckCbar <= 1; StuckCbar++) {
    assert(UmiUfsAcquireIdentity() && mContextPrepared && mRouteCount == 2);
    assert(*sctlr == 0 && *cbar == 0x10000U && s2cr[0] == 73 && s2cr[1] == 73);
    assert(UmiUfsReleaseIdentity() && !mRouteCount && !mContextPrepared);
    assert(!smr[0] && !smr[1] && s2cr[0] == 0x20000U && s2cr[1] == 0x20000U);
    assert(smr[4] == 0x84020820U && s2cr[4] == 4);
    assert(*cbar == (StuckCbar ? 0x10000U : 0));
    assert(*sctlr == (StuckCbar ? 0 : 0x1839A710U));
  }
  // A retained bypass configuration does not authorize a second acquisition.
  assert(!UmiUfsAcquireIdentity() && !mContextPrepared && !mRouteCount);
  puts("bank 73 mock: reference veto, exact restore, retained bypass and retry checked");
#else
  assert(!UmiUfsAcquireIdentity() && !mContextPrepared && !mRouteCount);
  assert(*cbar == 0 && *sctlr == 0x1839A710U);
  puts("bank 73 mock: unreserved profile refused");
#endif
}
#endif

int main(void) {
  EDKII_UFS_HC_DRIVER_INTERFACE interface = { NULL, Uic };
  UINT32 value = 0x12345678;
  UINT32 groups = 0;
  UINT8 cdb[16] = { 0x28 };
  assert(UmiUfsReadOnlyCommand(cdb, 10, 0, 0, 512));
  assert(!UmiUfsReadOnlyCommand(cdb, 10, 1, 512, 0));
  cdb[0] = 0x2A;
  assert(!UmiUfsReadOnlyCommand(cdb, 10, 0, 0, 512));
  cdb[0] = 0x9E; cdb[1] = 0x10;
  assert(UmiUfsReadOnlyCommand(cdb, 16, 0, 0, 32));
  cdb[1] = 0x11;
  assert(!UmiUfsReadOnlyCommand(cdb, 16, 0, 0, 32));
  cdb[0] = 0;
  assert(UmiUfsReadOnlyCommand(cdb, 6, 1, 0, 0));
  assert(!UmiUfsReadOnlyCommand(cdb, 6, 0, 0, 1));
  assert(UmiSmmuMatches(0x800000E0U, 0xE0));
  assert(!UmiSmmuMatches(0x000000E0U, 0xE0));
  assert(!UmiSmmuMatches(0x800000E0U, 0x4E0));
  assert(UmiSmmuMatches(0x840000E0U, 0x4E0));
  assert(UmiSurveyLayout((1U << 27) | 87U, 0, &groups) && groups == 87);
  assert(!UmiSurveyLayout((1U << 27) | 129U, 0, &groups));
  assert(!UmiSurveyLayout((1U << 27) | 1U, 8, &groups));
  assert(!UmiSurveyLayout(0, 0, &groups));
  assert(UmiSurveyMatches(0x840000E0U, 0x4E0));
  assert(!UmiSurveyMatches(0x800000E0U, 0x4E0));
  assert(UmiSmmuBypass(0x00010000U) && !UmiSmmuBypass(0) && !UmiSmmuBypass(0x20000U));
  assert(!UmiUfsAcquireIdentity());
  SmmuRegisters[SMMU_ID0 / 4] = (1U << 27) | 2;
  SmmuRegisters[SMMU_SMR / 4] = 0x800000E0U;
  SmmuRegisters[(SMMU_SMR + 4) / 4] = 0x800004E0U;
  SmmuRegisters[SMMU_S2CR / 4] = SmmuRegisters[(SMMU_S2CR + 4) / 4] = 0x10000U;
  assert(UmiUfsAcquireIdentity());
  SmmuRegisters[(SMMU_S2CR + 4) / 4] = 0;
  assert(!UmiUfsAcquireIdentity());
  SmmuRegisters[(SMMU_S2CR + 4) / 4] = 0x10000U;
  SmmuRegisters[0] = 8;
  assert(!UmiUfsAcquireIdentity());
  SmmuRegisters[0] = 0;
  SmmuRegisters[SMMU_SMR / 4] = SmmuRegisters[(SMMU_SMR + 4) / 4] = 0;
  SmmuRegisters[SMMU_S2CR / 4] = SmmuRegisters[(SMMU_S2CR + 4) / 4] = 0x123;
  RejectBypass = 1;
  assert(!UmiUfsAcquireIdentity());
  assert(mRouteCount == 0 && MatchEnables == 0 && SmmuRegisters[SMMU_S2CR / 4] == 0x123);
  RejectBypass = 0;
  RejectRoute = 1;
  assert(!UmiUfsAcquireIdentity());
  assert(mRouteCount == 0 && SmmuRegisters[SMMU_S2CR / 4] == 0x123);
  RejectRoute = 0;
  assert(UmiUfsAcquireIdentity());
  assert(SmmuRegisters[SMMU_SMR / 4] == 0x800000E0U);
  assert(SmmuRegisters[(SMMU_SMR + 4) / 4] == 0x800004E0U);
  UmiUfsReleaseIdentity();
  assert(SmmuRegisters[SMMU_SMR / 4] == 0 && SmmuRegisters[SMMU_S2CR / 4] == 0x123);
#if UMI_UFS_RESERVED_CONTEXT_BANK == 3
  assert(UmiSmmuBankLooksIdle(0) && UmiSmmuBankLooksIdle(0x100FFU));
  assert(!UmiSmmuBankLooksIdle(0x10000U) && !UmiSmmuBankLooksIdle(0x20000U) &&
         !UmiSmmuBankLooksIdle(0x30000U) && !UmiSmmuBankLooksIdle(0x10005U));
  for (RetainCbndx = 0; RetainCbndx < 2; RetainCbndx++) {
    UINT32 SctlrOrig = RetainCbndx ? 0x1079A712U : 0;
    // The reserved bank is stage-1 capable, not referenced, and may carry
    // firmware state; Linux clears SCTLR before programming CBAR.
    SmmuRegisters[SMMU_ID0 / 4] = (1U << 30) | (1U << 27) | 4U;
    SmmuRegisters[SMMU_ID1 / 4] = (1U << 28) | 4U;
    SmmuRegisters[SMMU_SMR / 4] = SmmuRegisters[(SMMU_SMR + 4) / 4] = 0;
    SmmuRegisters[SMMU_S2CR / 4] = SmmuRegisters[(SMMU_S2CR + 4) / 4] = 0x20000U;
    SmmuRegisters[(SMMU_PAGE_SIZE + 12) / 4] = 0x100FFU;
    SmmuRegisters[(4 + 3) * SMMU_PAGE_SIZE / 4] = SctlrOrig | BIT0;
    QcomQuirk = 1;
    ContextWrites = 0;
    assert(!UmiUfsAcquireIdentity() && !mContextPrepared && mRouteCount == 0);
    assert(ContextWrites == 0);
    SmmuRegisters[(4 + 3) * SMMU_PAGE_SIZE / 4] = SctlrOrig;
    SmmuRegisters[SMMU_ID1 / 4] |= 1U << 31;
    assert(!UmiUfsAcquireIdentity() && !mContextPrepared);
    SmmuRegisters[SMMU_ID1 / 4] &= ~(1U << 31);
    SmmuRegisters[(SMMU_SMR + 8) / 4] = 0x80000012U;
    SmmuRegisters[(SMMU_S2CR + 8) / 4] = 3;
    assert(!UmiUfsAcquireIdentity() && !mContextPrepared);
    SmmuRegisters[(SMMU_SMR + 8) / 4] = 0;
    SmmuRegisters[(SMMU_S2CR + 8) / 4] = 0;
    SmmuRegisters[(SMMU_PAGE_SIZE + 12) / 4] = 0x10000U;
    assert(!UmiUfsAcquireIdentity() && !mContextPrepared && mRouteCount == 0);
    SmmuRegisters[(SMMU_PAGE_SIZE + 12) / 4] = 0x100FFU;
    SmmuRegisters[(4 + 3) * SMMU_PAGE_SIZE / 4] = 0x1079A712U;
    RejectSctlr = 1;
    assert(!UmiUfsAcquireIdentity() && !mContextPrepared && mRouteCount == 0);
    assert(SmmuRegisters[(4 + 3) * SMMU_PAGE_SIZE / 4] == 0x1079A712U);
    assert(SmmuRegisters[(SMMU_PAGE_SIZE + 12) / 4] == 0x100FFU);
    RejectSctlr = 0;
    SmmuRegisters[(4 + 3) * SMMU_PAGE_SIZE / 4] = SctlrOrig;
    RejectCbar = 1;
    assert(!UmiUfsAcquireIdentity() && !mContextPrepared && mRouteCount == 0);
    RejectCbar = 0;
    assert(SmmuRegisters[(SMMU_PAGE_SIZE + 12) / 4] == 0x100FFU);
    assert(SmmuRegisters[(4 + 3) * SMMU_PAGE_SIZE / 4] == SctlrOrig);
    RejectTranslated = 1;
    assert(!UmiUfsAcquireIdentity() && !mContextPrepared && mRouteCount == 0);
    RejectTranslated = 0;
    assert(SmmuRegisters[(SMMU_PAGE_SIZE + 12) / 4] == 0x100FFU);
    assert(SmmuRegisters[(4 + 3) * SMMU_PAGE_SIZE / 4] == SctlrOrig);
    RejectSecondRoute = 1;
    assert(!UmiUfsAcquireIdentity() && !mContextPrepared && mRouteCount == 0);
    assert(SmmuRegisters[SMMU_SMR / 4] == 0 &&
           SmmuRegisters[SMMU_S2CR / 4] == (RetainCbndx ? 0x200FFU : 0x20000U));
    assert(SmmuRegisters[(SMMU_PAGE_SIZE + 12) / 4] == 0x100FFU);
    assert(SmmuRegisters[(4 + 3) * SMMU_PAGE_SIZE / 4] == SctlrOrig);
    RejectSecondRoute = 0;
    assert(UmiUfsAcquireIdentity() && mQcomQuirk && mContextPrepared);
    assert(SmmuRegisters[(SMMU_PAGE_SIZE + 12) / 4] == 0x10000U);
    assert(SmmuRegisters[(4 + 3) * SMMU_PAGE_SIZE / 4] == 0);
    assert(SmmuRegisters[SMMU_S2CR / 4] == 3 && SmmuRegisters[(SMMU_S2CR + 4) / 4] == 3);
    UmiUfsReleaseIdentity();
    assert(!mContextPrepared && !mQcomQuirk);
    assert(SmmuRegisters[(SMMU_PAGE_SIZE + 12) / 4] == 0x100FFU);
    assert(SmmuRegisters[(4 + 3) * SMMU_PAGE_SIZE / 4] == SctlrOrig);
    assert(SmmuRegisters[SMMU_S2CR / 4] == (RetainCbndx ? 0x200FFU : 0x20000U));
    assert(SmmuRegisters[(SMMU_S2CR + 4) / 4] == (RetainCbndx ? 0x200FFU : 0x20000U));
  }
  // Firmware can refuse to clear a programmed bypass CBAR. A lone bypass
  // state with SCTLR disabled matches what the Qualcomm Linux driver expects.
  SmmuRegisters[SMMU_ID0 / 4] = (1U << 30) | (1U << 27) | 4U;
  SmmuRegisters[SMMU_ID1 / 4] = (1U << 28) | 4U;
  SmmuRegisters[SMMU_SMR / 4] = SmmuRegisters[(SMMU_SMR + 4) / 4] = 0;
  SmmuRegisters[SMMU_S2CR / 4] = SmmuRegisters[(SMMU_S2CR + 4) / 4] = 0x20000U;
  SmmuRegisters[(SMMU_PAGE_SIZE + 12) / 4] = 0;
  SmmuRegisters[(4 + 3) * SMMU_PAGE_SIZE / 4] = 0x1079A712U;
  QcomQuirk = 1;
  StuckCbar = 1;
  assert(UmiUfsAcquireIdentity() && mContextPrepared);
  assert(SmmuRegisters[(SMMU_PAGE_SIZE + 12) / 4] == 0x10000U);
  assert(SmmuRegisters[(4 + 3) * SMMU_PAGE_SIZE / 4] == 0);
  assert(UmiUfsReleaseIdentity());
  assert(!mContextPrepared && SmmuRegisters[(SMMU_PAGE_SIZE + 12) / 4] == 0x10000U);
  assert(SmmuRegisters[(4 + 3) * SMMU_PAGE_SIZE / 4] == 0);
  StuckCbar = 0;
  QcomQuirk = 0;
  SmmuRegisters[SMMU_S2CR / 4] = SmmuRegisters[(SMMU_S2CR + 4) / 4] = 0x123;
#endif
  mController = &interface;
  assert(StopUfs() == EFI_NOT_STARTED && Writes == 0);
  assert(PlatformCallback(mController, EdkiiUfsHcPreHce, &interface) == EFI_NOT_READY && Writes == 0);
  Registers[HCE / 4] = BIT0;
  Registers[HCS / 4] = HCS_DP | HCS_UCRDY;
  Registers[QCOM_CFG1 / 4] = 0x1C00052C;
  Registers[UTRLDBR / 4] = 1;
  assert(PlatformCallback(mController, EdkiiUfsHcPreHce, &interface) == EFI_NOT_READY && Writes == 0);
  Registers[UTRLDBR / 4] = 0;
  assert(PlatformCallback(mController, EdkiiUfsHcPreHce, &interface) == EFI_NOT_READY && Writes == 0);
  Registers[UTMRLDBR / 4] = 1;
  assert(PlatformCallback(mController, EdkiiUfsHcPreHce, &interface) == EFI_NOT_READY && Writes == 0);
  Registers[UTMRLDBR / 4] = 0;
  Lane = 2; UicFailure = 1;
  assert(PlatformCallback(mController, EdkiiUfsHcPreHce, &interface) == EFI_NOT_READY && Writes == 0);
  UicFailure = 0;
  Registers[UTRLRSR / 4] = Registers[UTMRLRSR / 4] = 1;
  Stuck = 1;
  assert(PlatformCallback(mController, EdkiiUfsHcPreHce, &interface) == EFI_TIMEOUT);
  Stuck = 0; Writes = 0;
  assert(PlatformCallback(mController, EdkiiUfsHcPreHce, &interface) == EFI_SUCCESS && Writes == 2);
  assert(Access(TRUE, &mHost, EfiUfsHcWidthUint32, 0x100, 1, &value) == EFI_SUCCESS);
  value = 0;
  assert(Access(FALSE, &mHost, EfiUfsHcWidthUint32, 0x100, 1, &value) == EFI_SUCCESS && value == 0x12345678);
  assert(Access(TRUE, &mHost, EfiUfsHcWidthUint32, 0x101, 1, &value) == EFI_UNSUPPORTED);
  assert(Access(TRUE, &mHost, EfiUfsHcWidthUint32, UMI_UFS_SIZE - 4, 2, &value) == EFI_UNSUPPORTED);
  Registers[HCE / 4] = 1;
  Registers[UTRLRSR / 4] = 1;
  StuckTransferList = 1;
  assert(StopUfs() == EFI_TIMEOUT && !mStopped && mAdopted);
  assert(Registers[HCE / 4] == 0 && SmmuRegisters[SMMU_SMR / 4] == 0x800000E0U);
  StuckTransferList = 0;
  StopDmaAtExit(NULL, NULL);
  assert(Registers[HCE / 4] == 0 && Registers[UTRLRSR / 4] == 0 && Registers[UTMRLRSR / 4] == 0);
  assert(SmmuRegisters[SMMU_SMR / 4] == 0 && SmmuRegisters[SMMU_S2CR / 4] == 0x123);
  Writes = 0;
  assert(StopUfs() == EFI_SUCCESS && Writes == 0);
  assert(Access(TRUE, &mHost, EfiUfsHcWidthUint32, HCE, 1, &value) == EFI_NOT_READY && Writes == 0);
#if UMI_UFS_RESERVED_CONTEXT_BANK != 3
  test_bank73_handoff();
#endif
  puts("Umi UFS controller tests passed");
  return 0;
}
