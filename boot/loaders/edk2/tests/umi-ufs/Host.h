// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define STATIC static
#define CONST const
#define EFIAPI
#define VOID void
typedef uint64_t UINT64, EFI_PHYSICAL_ADDRESS, EFI_STATUS;
typedef uint32_t UINT32;
typedef uint16_t UINT16;
typedef uintptr_t UINTN;
typedef unsigned char UINT8;
typedef unsigned char BOOLEAN;
#define TRUE 1
#define FALSE 0
typedef int EFI_ALLOCATE_TYPE, EFI_MEMORY_TYPE;
typedef struct _EDKII_UFS_HOST_CONTROLLER_PROTOCOL EDKII_UFS_HOST_CONTROLLER_PROTOCOL;
typedef enum {
  EdkiiUfsHcOperationBusMasterRead, EdkiiUfsHcOperationBusMasterWrite,
  EdkiiUfsHcOperationBusMasterCommonBuffer, EdkiiUfsHcOperationMaximum
} EDKII_UFS_HOST_CONTROLLER_OPERATION;
typedef enum { EfiUfsHcWidthUint8, EfiUfsHcWidthUint16, EfiUfsHcWidthUint32,
  EfiUfsHcWidthUint64, EfiUfsHcWidthMaximum } EDKII_UFS_HOST_CONTROLLER_PROTOCOL_WIDTH;
struct _EDKII_UFS_HOST_CONTROLLER_PROTOCOL {
  EFI_STATUS (*GetUfsHcMmioBar)(EDKII_UFS_HOST_CONTROLLER_PROTOCOL *, UINTN *);
  EFI_STATUS (*AllocateBuffer)(EDKII_UFS_HOST_CONTROLLER_PROTOCOL *, EFI_ALLOCATE_TYPE, EFI_MEMORY_TYPE, UINTN, VOID **, UINT64);
  EFI_STATUS (*FreeBuffer)(EDKII_UFS_HOST_CONTROLLER_PROTOCOL *, UINTN, VOID *);
  EFI_STATUS (*Map)(EDKII_UFS_HOST_CONTROLLER_PROTOCOL *, EDKII_UFS_HOST_CONTROLLER_OPERATION, VOID *, UINTN *, EFI_PHYSICAL_ADDRESS *, VOID **);
  EFI_STATUS (*Unmap)(EDKII_UFS_HOST_CONTROLLER_PROTOCOL *, VOID *);
  EFI_STATUS (*Flush)(EDKII_UFS_HOST_CONTROLLER_PROTOCOL *);
  EFI_STATUS (*Read)(EDKII_UFS_HOST_CONTROLLER_PROTOCOL *, EDKII_UFS_HOST_CONTROLLER_PROTOCOL_WIDTH, UINT64, UINTN, VOID *);
  EFI_STATUS (*Write)(EDKII_UFS_HOST_CONTROLLER_PROTOCOL *, EDKII_UFS_HOST_CONTROLLER_PROTOCOL_WIDTH, UINT64, UINTN, VOID *);
};
typedef struct { UINT64 BaseAddress, Length, Capabilities, Attributes; int GcdMemoryType; } EFI_GCD_MEMORY_SPACE_DESCRIPTOR;
#define EFI_SUCCESS 0
#define EFI_INVALID_PARAMETER 2
#define EFI_UNSUPPORTED 3
#define EFI_OUT_OF_RESOURCES 4
#define EFI_ACCESS_DENIED 5
#define EFI_DEVICE_ERROR 6
#define EFI_ERROR(s) ((s) != EFI_SUCCESS)
#define AllocateAnyPages 0
#define AllocateMaxAddress 1
#define EfiBootServicesData 4
#define MAX_UINTN UINTPTR_MAX
#define MAX_UINT32 UINT32_MAX
#define EFI_PAGE_SIZE 4096
#define EFI_PAGE_MASK 4095
#define EFI_PAGES_TO_SIZE(p) ((p) * EFI_PAGE_SIZE)
#define EFI_SIZE_TO_PAGES(n) (((n) + EFI_PAGE_MASK) / EFI_PAGE_SIZE)
#define EFI_MEMORY_UC 1ULL
#define EFI_MEMORY_WC 2ULL
#define EFI_MEMORY_WT 4ULL
#define EFI_MEMORY_WB 8ULL
#define EFI_MEMORY_UCE 16ULL
typedef struct LIST_ENTRY { struct LIST_ENTRY *ForwardLink, *BackLink; } LIST_ENTRY;
#define INITIALIZE_LIST_HEAD_VARIABLE(n) { &(n), &(n) }
#define BASE_CR(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))
#define GetFirstNode(h) ((h)->ForwardLink)
#define GetNextNode(h, e) ((e)->ForwardLink)
#define IsNull(h, e) ((h) == (e))
static void InsertTailList(LIST_ENTRY *h, LIST_ENTRY *e) {
  e->BackLink = h->BackLink; e->ForwardLink = h;
  h->BackLink->ForwardLink = e; h->BackLink = e;
}
static void RemoveEntryList(LIST_ENTRY *e) {
  e->BackLink->ForwardLink = e->ForwardLink; e->ForwardLink->BackLink = e->BackLink;
}
static void *AllocateZeroPool(size_t n) { return calloc(1, n); }
static void FreePool(void *p) { free(p); }
static void *CopyMem(void *d, const void *s, size_t n) { return memcpy(d, s, n); }
static void *ZeroMem(void *d, size_t n) { return memset(d, 0, n); }
static void MemoryFence(void) {}
static inline void CpuDeadLoop(void) { abort(); }
static void *WriteBackInvalidateDataCacheRange(void *p, size_t n) { (void)n; return p; }
typedef struct {
  EFI_STATUS (*AllocatePages)(int, int, UINTN, EFI_PHYSICAL_ADDRESS *);
  EFI_STATUS (*FreePages)(EFI_PHYSICAL_ADDRESS, UINTN);
#ifdef UMI_CONTROLLER_TEST
  EFI_STATUS (*InstallMultipleProtocolInterfaces)(VOID **, ...);
  EFI_STATUS (*CreateEvent)(UINT32, UINTN, VOID (*)(VOID *, VOID *), VOID *, VOID **);
  EFI_STATUS (*CloseEvent)(VOID *);
#endif
} HOST_BOOT_SERVICES;
typedef struct {
  EFI_STATUS (*GetMemorySpaceDescriptor)(EFI_PHYSICAL_ADDRESS, EFI_GCD_MEMORY_SPACE_DESCRIPTOR *);
  EFI_STATUS (*SetMemorySpaceAttributes)(EFI_PHYSICAL_ADDRESS, UINT64, UINT64);
#ifdef UMI_CONTROLLER_TEST
  EFI_STATUS (*AddMemorySpace)(int, EFI_PHYSICAL_ADDRESS, UINT64, UINT64);
  EFI_STATUS (*RemoveMemorySpace)(EFI_PHYSICAL_ADDRESS, UINT64);
#endif
} HOST_DXE_SERVICES;
extern HOST_BOOT_SERVICES *gBS;
extern HOST_DXE_SERVICES *gDS;
#ifdef UMI_CONTROLLER_TEST
#include "ControllerHost.h"
#endif
