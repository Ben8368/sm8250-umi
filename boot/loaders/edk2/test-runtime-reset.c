// SPDX-License-Identifier: GPL-2.0-only
// Exercise the runtime MMIO overlay against mock GCD and virtual mappings.
#include "UmiRuntimeReset.c"
#include <assert.h>
#include <string.h>

EFI_GUID gEfiEventReadyToBootGuid;
static BOOLEAN runtime;
static UINTN fail_publish;
static UINTN fail_convert;
static unsigned published;
static unsigned capabilities;

static EFI_STATUS EFIAPI
GetDescriptor (EFI_PHYSICAL_ADDRESS Address, EFI_GCD_MEMORY_SPACE_DESCRIPTOR *Descriptor)
{
  *Descriptor = (EFI_GCD_MEMORY_SPACE_DESCRIPTOR){
    .BaseAddress = Address,
    .Length = EFI_PAGE_SIZE,
    .GcdMemoryType = EfiGcdMemoryTypeMemoryMappedIo,
    .Capabilities = EFI_MEMORY_UC,
    .Attributes = EFI_MEMORY_UC,
  };
  return EFI_SUCCESS;
}

static EFI_STATUS EFIAPI
SetCapabilities (EFI_PHYSICAL_ADDRESS Address, UINT64 Length, UINT64 Attributes)
{
  assert (Length == EFI_PAGE_SIZE);
  assert ((Attributes & ~EFI_MEMORY_RUNTIME) == EFI_MEMORY_UC);
  if (Attributes & EFI_MEMORY_RUNTIME) {
    capabilities++;
  } else {
    capabilities--;
  }
  return EFI_SUCCESS;
}

static EFI_STATUS EFIAPI
SetAttributes (EFI_PHYSICAL_ADDRESS Address, UINT64 Length, UINT64 Attributes)
{
  assert (Length == EFI_PAGE_SIZE);
  assert ((Attributes & ~EFI_MEMORY_RUNTIME) == EFI_MEMORY_UC);
  if (Attributes & EFI_MEMORY_RUNTIME) {
    if (Address == fail_publish) {
      return EFI_DEVICE_ERROR;
    }
    published++;
  } else {
    published--;
  }
  return EFI_SUCCESS;
}

static EFI_STATUS EFIAPI CloseEvent (EFI_EVENT Event) { return EFI_SUCCESS; }

static EFI_DXE_SERVICES dxe = {
  .GetMemorySpaceDescriptor = GetDescriptor,
  .SetMemorySpaceAttributes = SetAttributes,
  .SetMemorySpaceCapabilities = SetCapabilities,
};
static EFI_BOOT_SERVICES boot = { .CloseEvent = CloseEvent };
EFI_DXE_SERVICES *gDS = &dxe;
EFI_BOOT_SERVICES *gBS = &boot;

BOOLEAN EFIAPI EfiAtRuntime (VOID) { return runtime; }

static UINTN VirtualPage (UINTN Physical) { return 0x100000000ULL + 2 * Physical; }

EFI_STATUS EFIAPI EfiConvertPointer (UINTN Flags, VOID **Pointer)
{
  if ((UINTN)*Pointer == fail_convert) {
    return EFI_NOT_FOUND;
  }
  *Pointer = (VOID *)VirtualPage ((UINTN)*Pointer);
  return EFI_SUCCESS;
}

EFI_STATUS UmiSpmiFindApid (UINT16 Ppid, BOOLEAN Write, UINTN *Apid)
{
  assert (!runtime && Write && Ppid == 8);
  *Apid = 511;
  return EFI_SUCCESS;
}

int main (int argc, char **argv)
{
  BOOLEAN identity;

  assert (argc == 2);
  identity = strcmp (argv[1], "identity") == 0;
  if (strcmp (argv[1], "publish-failure") == 0) {
    fail_publish = UMI_PSHOLD;
  } else if (strcmp (argv[1], "convert-failure") == 0) {
    fail_convert = UMI_SPMI_CORE + EFI_PAGE_SIZE;
  } else {
    assert (identity || strcmp (argv[1], "success") == 0);
  }

  assert (UmiResetMmio (UMI_PSHOLD) == UMI_PSHOLD);
  PublishResetMmio (NULL, NULL);
  assert (published == (fail_publish ? 0 : 7));
  assert (capabilities == published);
  runtime = TRUE;
  assert (UmiResetMmio (UMI_PSHOLD) == (fail_publish ? 0 : UMI_PSHOLD));
  if (identity) {
    assert (UmiResetMmio (UMI_SPMI_CORE + 0x10FC) == UMI_SPMI_CORE + 0x10FC);
    assert (UmiResetMmio (UMI_IMEM_COOKIE) == UMI_IMEM_COOKIE);
    assert (UmiResetMmio (UMI_PSHOLD + EFI_PAGE_SIZE) == 0);
    return 0;
  }
  ConvertResetMmio (NULL, NULL);
  if (fail_publish || fail_convert) {
    assert (UmiResetMmio (UMI_SPMI_CORE) == 0);
    assert (UmiResetMmio (UMI_PSHOLD) == 0);
    return 0;
  }

  assert (UmiResetMmio (UMI_SPMI_CORE + 0xFFC) == VirtualPage (UMI_SPMI_CORE) + 0xFFC);
  assert (UmiResetMmio (UMI_SPMI_CORE + 0x1000) == VirtualPage (UMI_SPMI_CORE + 0x1000));
  assert (UmiResetMmio (UMI_SPMI_OWNERSHIP + 511 * 4) == VirtualPage (0x0C40A000) + 0xEFC);
  assert (UmiResetMmio (UMI_SPMI_WRITE + 511 * 0x10000) == VirtualPage (UMI_SPMI_WRITE + 511 * 0x10000));
  assert (UmiResetMmio (UMI_SPMI_OBSERVER + 511 * 0x80 + 0x18) == VirtualPage (UMI_SPMI_OBSERVER + 0xF000) + 0xF98);
  assert (UmiResetMmio (UMI_IMEM_COOKIE) == VirtualPage (0x146BF000) + 0x65C);
  assert (UmiResetMmio (UMI_PSHOLD + EFI_PAGE_SIZE) == 0);
  return 0;
}
