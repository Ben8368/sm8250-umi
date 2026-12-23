// SPDX-License-Identifier: GPL-2.0-only
#include "UmiUfsDma.c"
#include <stdio.h>

static int PagesAllocated, FailAttributes, FailAllocate;
static EFI_STATUS Allocate(int type, int memory, UINTN pages, EFI_PHYSICAL_ADDRESS *address) {
  void *p;
  (void)type; (void)memory;
  if (FailAllocate) return EFI_OUT_OF_RESOURCES;
  p = aligned_alloc(EFI_PAGE_SIZE, EFI_PAGES_TO_SIZE(pages));
  if (!p) return EFI_OUT_OF_RESOURCES;
  *address = (uintptr_t)p; PagesAllocated++; return EFI_SUCCESS;
}
static EFI_STATUS Release(EFI_PHYSICAL_ADDRESS p, UINTN pages) {
  (void)pages; free((void *)(uintptr_t)p); PagesAllocated--; return EFI_SUCCESS;
}
static EFI_STATUS Describe(EFI_PHYSICAL_ADDRESS p, EFI_GCD_MEMORY_SPACE_DESCRIPTOR *d) {
  (void)p; d->BaseAddress = 0; d->Length = UINT64_MAX;
  d->Capabilities = EFI_MEMORY_UC | EFI_MEMORY_WB; d->Attributes = EFI_MEMORY_WB;
  return EFI_SUCCESS;
}
static EFI_STATUS Attributes(EFI_PHYSICAL_ADDRESS p, UINT64 size, UINT64 attr) {
  (void)p; (void)size; (void)attr; return FailAttributes ? EFI_DEVICE_ERROR : EFI_SUCCESS;
}
static HOST_BOOT_SERVICES Boot = { Allocate, Release };
static HOST_DXE_SERVICES Dxe = { Describe, Attributes };
HOST_BOOT_SERVICES *gBS = &Boot;
HOST_DXE_SERVICES *gDS = &Dxe;

int main(void) {
  EDKII_UFS_HOST_CONTROLLER_PROTOCOL hc = {0};
  UINT8 data[32];
  UINTN bytes = sizeof(data);
  EFI_PHYSICAL_ADDRESS device;
  void *mapping, *buffer;
  memset(data, 0x5a, sizeof(data));
  assert(UmiUfsMap(&hc, EdkiiUfsHcOperationBusMasterRead, data, &bytes, &device, &mapping) == EFI_SUCCESS);
  assert(device != (uintptr_t)data && memcmp((void *)(uintptr_t)device, data, bytes) == 0);
  assert(UmiUfsUnmap(&hc, mapping) == EFI_SUCCESS && PagesAllocated == 0);
  assert(UmiUfsUnmap(&hc, mapping) == EFI_INVALID_PARAMETER);
  assert(UmiUfsMap(&hc, EdkiiUfsHcOperationBusMasterWrite, data, &bytes, &device, &mapping) == EFI_SUCCESS);
  memset((void *)(uintptr_t)device, 0xa5, bytes);
  assert(UmiUfsUnmap(&hc, mapping) == EFI_SUCCESS && data[0] == 0xa5 && PagesAllocated == 0);
  assert(UmiUfsAllocateBuffer(&hc, AllocateAnyPages, EfiBootServicesData, 1, &buffer, 0) == EFI_SUCCESS);
  assert(UmiUfsMap(&hc, EdkiiUfsHcOperationBusMasterCommonBuffer, buffer, &bytes, &device, &mapping) == EFI_SUCCESS);
  assert(device == (uintptr_t)buffer && UmiUfsFreeBuffer(&hc, 1, buffer) == EFI_ACCESS_DENIED);
  assert(UmiUfsUnmap(&hc, mapping) == EFI_SUCCESS);
  bytes = EFI_PAGE_SIZE + 1;
  assert(UmiUfsMap(&hc, EdkiiUfsHcOperationBusMasterCommonBuffer, buffer, &bytes, &device, &mapping) == EFI_UNSUPPORTED);
  FailAttributes = 1;
  assert(UmiUfsFreeBuffer(&hc, 1, buffer) == EFI_DEVICE_ERROR && PagesAllocated == 1);
  FailAttributes = 0;
  assert(UmiUfsFreeBuffer(&hc, 1, buffer) == EFI_SUCCESS && PagesAllocated == 0);
  FailAllocate = 1;
  assert(UmiUfsMap(&hc, EdkiiUfsHcOperationBusMasterRead, data, &bytes, &device, &mapping) == EFI_OUT_OF_RESOURCES);
  assert(IsNull(&mBuffers, GetFirstNode(&mBuffers)) && IsNull(&mMappings, GetFirstNode(&mMappings)));
  puts("Umi UFS DMA tests passed");
  return 0;
}
