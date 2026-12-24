// SPDX-License-Identifier: GPL-2.0-only
// Run the DXE entry with read-once MMIO and capture both debug frames.
#include "Host.h"
#include <stdio.h>
#include <stdarg.h>

#undef DEBUG
#define DEBUG(args) SurveyDebug args
static void SurveyDebug(UINTN level, const char *format, ...) {
  va_list args;
  assert(level == DEBUG_ERROR);
  va_start(args, format);
  vprintf(format, args);
  va_end(args);
}

static UINT32 CalculateCrc32(VOID *data, UINTN size) {
  const UINT32 expected[] = { 0x00250406, 0x4C017E57, 0x6000004A, 4, 0x84020820, 4 };
  assert(size == sizeof(expected) && memcmp(data, expected, size) == 0);
  return 0xB41E5C6C;
}

#include "UmiSmmuSurveyDxe.c"

static unsigned reads[SMMU_PAGE / 4];
UINT32 MmioRead32(UINTN address) {
  assert(address >= SMMU_BASE && address < SMMU_BASE + SMMU_PAGE && address % 4 == 0);
  UINTN offset = address - SMMU_BASE;
  assert(++reads[offset / 4] == 1);
  switch (offset) {
    case 0: return 0x00250406;
    case 0x20: return 0x4C017E57;
    case 0x24: return 0x6000004A;
    case SMMU_SMR + 16: return 0x84020820;
    case SMMU_S2CR + 16: return 4;
    default:
      assert(offset >= SMMU_SMR && offset < SMMU_SMR + 87 * 4);
      return 0;
  }
}

static EFI_STATUS Describe(EFI_PHYSICAL_ADDRESS address, EFI_GCD_MEMORY_SPACE_DESCRIPTOR *desc) {
  assert(address == SMMU_BASE);
  desc->BaseAddress = address;
  desc->Length = SMMU_PAGE;
  desc->Attributes = EFI_MEMORY_UC;
  desc->GcdMemoryType = EfiGcdMemoryTypeMemoryMappedIo;
  return EFI_SUCCESS;
}

static HOST_DXE_SERVICES services = { .GetMemorySpaceDescriptor = Describe };
HOST_DXE_SERVICES *gDS = &services;

int main(void) {
  assert(UmiSmmuSurveyEntry(NULL, NULL) == EFI_SUCCESS);
  for (unsigned i = 0; i < 87; i++) assert(reads[SMMU_SMR / 4 + i] == 1);
  return 0;
}
