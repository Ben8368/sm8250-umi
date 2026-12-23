// SPDX-License-Identifier: BSD-2-Clause-Patent
#include <PiDxe.h>
#include <Guid/EventGroup.h>
#include <Library/ArmLib.h>
#include <Library/DxeServicesTableLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiRuntimeLib.h>
#include "UmiRuntimeReset.h"

typedef struct {
  UINTN Physical;
  VOID  *Virtual;
  UINT64 OriginalAttributes;
  UINT64 OriginalCapabilities;
} RESET_MMIO;

// The 512 channel-map registers span two pages. Only the primary PON
// peripheral's observer and write pages are needed after ExitBootServices.
STATIC RESET_MMIO mResetMmio[] = {
  { UMI_SPMI_CORE },
  { UMI_SPMI_CORE + EFI_PAGE_SIZE },
  { UMI_SPMI_OWNERSHIP & ~(UINTN)EFI_PAGE_MASK },
  { UMI_PSHOLD },
  { UMI_IMEM_COOKIE & ~(UINTN)EFI_PAGE_MASK },
  { 0 }, // PON write channel
  { 0 }, // PON observer channel
};

STATIC BOOLEAN mMmioReady;

UINTN
UmiResetMmio (UINTN Physical)
{
  UINTN Index;
  UINTN Offset;

  if (!EfiAtRuntime ()) {
    return Physical;
  }
  if (!mMmioReady) {
    return 0;
  }
  for (Index = 0; Index < ARRAY_SIZE (mResetMmio); Index++) {
    Offset = Physical - mResetMmio[Index].Physical;
    if (Offset <= EFI_PAGE_SIZE - sizeof (UINT32)) {
      return (UINTN)mResetMmio[Index].Virtual + Offset;
    }
  }
  return 0;
}

STATIC VOID EFIAPI
ConvertResetMmio (EFI_EVENT Event, VOID *Context)
{
  UINTN Index;

  if (!mMmioReady) {
    return;
  }
  mMmioReady = FALSE;
  for (Index = 0; Index < ARRAY_SIZE (mResetMmio); Index++) {
    if (EFI_ERROR (EfiConvertPointer (0, &mResetMmio[Index].Virtual))) {
      return;
    }
  }
  mMmioReady = TRUE;
}

STATIC EFI_STATUS
PublishRange (RESET_MMIO *Range)
{
  EFI_GCD_MEMORY_SPACE_DESCRIPTOR Descriptor;
  EFI_STATUS Status;

  Status = gDS->GetMemorySpaceDescriptor (Range->Physical, &Descriptor);
  if (EFI_ERROR (Status)) {
    return Status;
  }
  if (Descriptor.GcdMemoryType != EfiGcdMemoryTypeMemoryMappedIo ||
      Descriptor.Length - (Range->Physical - Descriptor.BaseAddress) < EFI_PAGE_SIZE ||
      (Descriptor.Attributes & EFI_MEMORY_CACHETYPE_MASK & ~EFI_MEMORY_UC) != 0) {
    return EFI_UNSUPPORTED;
  }
  Range->OriginalAttributes = Descriptor.Attributes;
  Range->OriginalCapabilities = Descriptor.Capabilities;
  Status = gDS->SetMemorySpaceCapabilities (
                  Range->Physical, EFI_PAGE_SIZE,
                  Descriptor.Capabilities | EFI_MEMORY_UC | EFI_MEMORY_RUNTIME
                  );
  if (EFI_ERROR (Status)) {
    return Status;
  }
  Status = gDS->SetMemorySpaceAttributes (
                  Range->Physical, EFI_PAGE_SIZE,
                  Descriptor.Attributes | EFI_MEMORY_UC | EFI_MEMORY_RUNTIME
                  );
  if (EFI_ERROR (Status)) {
    gDS->SetMemorySpaceCapabilities (Range->Physical, EFI_PAGE_SIZE, Descriptor.Capabilities);
  }
  return Status;
}

STATIC VOID EFIAPI
PublishResetMmio (EFI_EVENT Event, VOID *Context)
{
  UINTN Apid;
  UINTN Index;

  gBS->CloseEvent (Event);
  if (EFI_ERROR (UmiSpmiFindApid (0x008, TRUE, &Apid))) {
    return;
  }
  mResetMmio[ARRAY_SIZE (mResetMmio) - 2].Physical = UMI_SPMI_WRITE + Apid * 0x10000;
  mResetMmio[ARRAY_SIZE (mResetMmio) - 1].Physical = (UMI_SPMI_OBSERVER + Apid * 0x80) & ~(UINTN)EFI_PAGE_MASK;
  for (Index = 0; Index < ARRAY_SIZE (mResetMmio); Index++) {
    if (EFI_ERROR (PublishRange (&mResetMmio[Index]))) {
      while (Index > 0) {
        RESET_MMIO *Range = &mResetMmio[--Index];
        gDS->SetMemorySpaceAttributes (Range->Physical, EFI_PAGE_SIZE, Range->OriginalAttributes);
        gDS->SetMemorySpaceCapabilities (Range->Physical, EFI_PAGE_SIZE, Range->OriginalCapabilities);
      }
      return;
    }
    // The runtime interface keeps physical addresses until the OS supplies
    // a virtual map. Arm64 Linux can retain identity mappings and omit it.
    mResetMmio[Index].Virtual = (VOID *)mResetMmio[Index].Physical;
  }
  mMmioReady = TRUE;
}

EFI_STATUS EFIAPI
UmiRuntimeResetInitialize (EFI_HANDLE ImageHandle, EFI_SYSTEM_TABLE *SystemTable)
{
  EFI_EVENT ReadyEvent;
  EFI_EVENT VirtualEvent;
  EFI_STATUS Status;

  Status = gBS->CreateEvent (EVT_SIGNAL_VIRTUAL_ADDRESS_CHANGE, TPL_NOTIFY,
                            ConvertResetMmio, NULL, &VirtualEvent);
  if (EFI_ERROR (Status)) {
    return Status;
  }
  Status = gBS->CreateEventEx (EVT_NOTIFY_SIGNAL, TPL_CALLBACK, PublishResetMmio,
                              NULL, &gEfiEventReadyToBootGuid, &ReadyEvent);
  if (EFI_ERROR (Status)) {
    gBS->CloseEvent (VirtualEvent);
  }
  return Status;
}
