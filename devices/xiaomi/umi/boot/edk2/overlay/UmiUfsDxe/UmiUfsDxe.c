// SPDX-License-Identifier: GPL-2.0-only
// Experimental SM8250 UFS handoff adapter. The generic EDK II driver owns UFS commands.
#include "UmiUfs.h"
#include "UmiUfsControl.h"
#include <PiDxe.h>
#include <Protocol/DevicePath.h>
#include <Protocol/UfsHostControllerPlatform.h>
#include <Library/BaseLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/DxeServicesTableLib.h>
#include <Library/DevicePathLib.h>
#include <Library/IoLib.h>
#include <Library/TimerLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/DebugLib.h>

#define HCS       0x30
#define HCE       0x34
#define UTRLDBR   0x58
#define UTRLRSR   0x60
#define UTMRLDBR  0x78
#define UTMRLRSR  0x80
#define HCS_DP    BIT0
#define HCS_UCRDY BIT3
#define QCOM_CFG1 0xDC

STATIC EFI_HANDLE mController;
STATIC EFI_EVENT mExitEvent;
STATIC BOOLEAN mAdopted;
STATIC BOOLEAN mStopped;
STATIC EFI_GUID mUmiUfsPathGuid = { 0x4f22e6ab, 0x8b23, 0x47d4, { 0x96, 0x43, 0x72, 0x38, 0x2c, 0x48, 0x66, 0x19 } };
STATIC struct {
  VENDOR_DEVICE_PATH Vendor;
  EFI_DEVICE_PATH_PROTOCOL End;
} mPath;

STATIC EFI_STATUS EFIAPI
GetBase (EDKII_UFS_HOST_CONTROLLER_PROTOCOL *This, UINTN *Base)
{
  if (This == NULL || Base == NULL) {
    return EFI_INVALID_PARAMETER;
  }
  *Base = UMI_UFS_BASE;
  return EFI_SUCCESS;
}

// Width, alignment and range are checked before touching the controller.
STATIC EFI_STATUS
Access (BOOLEAN Write, EDKII_UFS_HOST_CONTROLLER_PROTOCOL *This,
  EDKII_UFS_HOST_CONTROLLER_PROTOCOL_WIDTH Width, UINT64 Offset, UINTN Count, VOID *Buffer)
{
  UINTN Size, Index, Address;
  UINT64 Value;
  UINT8 *Bytes;
  if (This == NULL || Buffer == NULL || (UINTN)Width >= EfiUfsHcWidthMaximum || Count == 0) {
    return EFI_INVALID_PARAMETER;
  }
  Size = (UINTN)1 << Width;
  if ((Offset & (Size - 1)) != 0 || Offset >= UMI_UFS_SIZE || Count > (UMI_UFS_SIZE - Offset) / Size) {
    return EFI_UNSUPPORTED;
  }
  if (Write && mStopped) {
    return EFI_NOT_READY;
  }
  Address = UMI_UFS_BASE + (UINTN)Offset;
  Bytes = Buffer;
  for (Index = 0; Index < Count; Index++, Address += Size, Bytes += Size) {
    Value = 0;
    if (Write) {
      CopyMem (&Value, Bytes, Size);
      switch (Width) {
        case EfiUfsHcWidthUint8: MmioWrite8 (Address, (UINT8)Value); break;
        case EfiUfsHcWidthUint16: MmioWrite16 (Address, (UINT16)Value); break;
        case EfiUfsHcWidthUint32: MmioWrite32 (Address, (UINT32)Value); break;
        default: MmioWrite64 (Address, Value); break;
      }
    } else {
      switch (Width) {
        case EfiUfsHcWidthUint8: Value = MmioRead8 (Address); break;
        case EfiUfsHcWidthUint16: Value = MmioRead16 (Address); break;
        case EfiUfsHcWidthUint32: Value = MmioRead32 (Address); break;
        default: Value = MmioRead64 (Address); break;
      }
      CopyMem (Bytes, &Value, Size);
    }
  }
  return EFI_SUCCESS;
}

STATIC EFI_STATUS EFIAPI
ReadReg (EDKII_UFS_HOST_CONTROLLER_PROTOCOL *This, EDKII_UFS_HOST_CONTROLLER_PROTOCOL_WIDTH Width,
  UINT64 Offset, UINTN Count, VOID *Buffer)
{
  return Access (FALSE, This, Width, Offset, Count, Buffer);
}

STATIC EFI_STATUS EFIAPI
WriteReg (EDKII_UFS_HOST_CONTROLLER_PROTOCOL *This, EDKII_UFS_HOST_CONTROLLER_PROTOCOL_WIDTH Width,
  UINT64 Offset, UINTN Count, VOID *Buffer)
{
  return Access (TRUE, This, Width, Offset, Count, Buffer);
}

STATIC EFI_STATUS EFIAPI
Flush (EDKII_UFS_HOST_CONTROLLER_PROTOCOL *This)
{
  if (This == NULL) {
    return EFI_INVALID_PARAMETER;
  }
  MemoryFence ();
  (VOID)MmioRead32 (UMI_UFS_BASE + HCS);
  return EFI_SUCCESS;
}

// Stop DMA before restoring the inherited SMMU routes.
STATIC EFI_STATUS EFIAPI
StopUfs (VOID)
{
  UINTN Retry;
  BOOLEAN Restored;
  if (!mAdopted) {
    return mStopped ? EFI_SUCCESS : EFI_NOT_STARTED;
  }
  MmioWrite32 (UMI_UFS_BASE + UTRLRSR, 0);
  MmioWrite32 (UMI_UFS_BASE + UTMRLRSR, 0);
  MmioWrite32 (UMI_UFS_BASE + HCE, 0);
  for (Retry = 0; Retry < 10000; Retry++) {
    if ((MmioRead32 (UMI_UFS_BASE + HCE) & BIT0) == 0 &&
        (MmioRead32 (UMI_UFS_BASE + UTRLRSR) & BIT0) == 0 &&
        (MmioRead32 (UMI_UFS_BASE + UTMRLRSR) & BIT0) == 0) {
      MemoryFence ();
      Restored = UmiUfsReleaseIdentity ();
      mAdopted = FALSE;
      mStopped = TRUE;
      if (!Restored) {
        DEBUG ((DEBUG_ERROR, "UmiUfs: DMA stopped but SMMU restoration failed\n"));
        return EFI_DEVICE_ERROR;
      }
      DEBUG ((DEBUG_ERROR, "UmiUfs: DMA stopped and SMMU routes restored\n"));
      return EFI_SUCCESS;
    }
    MicroSecondDelay (100);
  }
  DEBUG ((DEBUG_ERROR, "UmiUfs: DMA stop timeout HCE=%08x HCS=%08x UTRLRSR=%08x UTMRLRSR=%08x UTRLDBR=%08x UTMRLDBR=%08x\n",
          MmioRead32 (UMI_UFS_BASE + HCE), MmioRead32 (UMI_UFS_BASE + HCS),
          MmioRead32 (UMI_UFS_BASE + UTRLRSR), MmioRead32 (UMI_UFS_BASE + UTMRLRSR),
          MmioRead32 (UMI_UFS_BASE + UTRLDBR), MmioRead32 (UMI_UFS_BASE + UTMRLDBR)));
  return EFI_TIMEOUT;
}

STATIC UMI_UFS_CONTROL_PROTOCOL mControl = { StopUfs };
STATIC EFI_GUID mControlGuid = UMI_UFS_CONTROL_GUID;

// Boot-services DMA buffers may be reclaimed immediately after ExitBootServices.
STATIC VOID EFIAPI
StopDmaAtExit (EFI_EVENT Event, VOID *Context)
{
  EFI_STATUS Status = StopUfs ();
  if (EFI_ERROR (Status) && Status != EFI_NOT_STARTED) {
    DEBUG ((DEBUG_ERROR, "UmiUfs: cannot stop DMA at ExitBootServices\n"));
  }
}

STATIC EDKII_UFS_HOST_CONTROLLER_PROTOCOL mHost = {
  GetBase, UmiUfsAllocateBuffer, UmiUfsFreeBuffer, UmiUfsMap, UmiUfsUnmap, Flush, ReadReg, WriteReg
};

STATIC EFI_STATUS EFIAPI
PlatformCallback (EFI_HANDLE Controller, EDKII_UFS_HC_PLATFORM_CALLBACK_PHASE Phase, VOID *Data)
{
  EDKII_UFS_HC_DRIVER_INTERFACE *Interface;
  EDKII_UIC_COMMAND Command;
  EFI_STATUS Status;
  UINTN Retry;
  UINT32 Hce, Hcs, Config, Transfer, Task;
  if (Controller != mController || Data == NULL) {
    return EFI_UNSUPPORTED;
  }
  if (Phase != EdkiiUfsHcPreHce) {
    return EFI_SUCCESS;
  }
  if (mStopped) {
    return EFI_NOT_READY;
  }
  // Require an active, idle link. Verify UIC access before adopting it.
  Hce = MmioRead32 (UMI_UFS_BASE + HCE);
  Hcs = MmioRead32 (UMI_UFS_BASE + HCS);
  Config = MmioRead32 (UMI_UFS_BASE + QCOM_CFG1);
  Transfer = MmioRead32 (UMI_UFS_BASE + UTRLDBR);
  Task = MmioRead32 (UMI_UFS_BASE + UTMRLDBR);
  if ((Hce & BIT0) == 0 || (Hcs & (HCS_DP | HCS_UCRDY)) != (HCS_DP | HCS_UCRDY) ||
      Transfer != 0 || Task != 0) {
    DEBUG ((DEBUG_ERROR, "UmiUfs: no idle handoff HCE=%08x HCS=%08x CFG1=%08x UTRLDBR=%08x UTMRLDBR=%08x\n",
            Hce, Hcs, Config, Transfer, Task));
    return EFI_NOT_READY;
  }
  Interface = Data;
  if (Interface->UfsExecUicCommand == NULL) {
    return EFI_UNSUPPORTED;
  }
  // DME_GET PA_ConnectedTxDataLanes confirms that the link is usable.
  Command.Opcode = 0x01;
  Command.Arg1 = 0x1561U << 16;
  Command.Arg2 = 0;
  Command.Arg3 = 0;
  Status = Interface->UfsExecUicCommand (Interface, &Command);
  if (EFI_ERROR (Status) || (Command.Arg3 & 0xFF) == 0) {
    DEBUG ((DEBUG_ERROR, "UmiUfs: connected lane query failed %r ARG2=%08x ARG3=%08x CFG1=%08x\n",
            Status, Command.Arg2, Command.Arg3, Config));
    return EFI_NOT_READY;
  }
  if (!UmiUfsAcquireIdentity ()) {
    DEBUG ((DEBUG_ERROR, "UmiUfs: SMMU identity route unavailable\n"));
    return EFI_UNSUPPORTED;
  }
  mAdopted = TRUE;
  MmioWrite32 (UMI_UFS_BASE + UTRLRSR, 0);
  MmioWrite32 (UMI_UFS_BASE + UTMRLRSR, 0);
  for (Retry = 0; Retry < 1000; Retry++) {
    if ((MmioRead32 (UMI_UFS_BASE + UTRLRSR) & BIT0) == 0 &&
        (MmioRead32 (UMI_UFS_BASE + UTMRLRSR) & BIT0) == 0) {
      DEBUG ((DEBUG_ERROR, "UmiUfs: adopted idle link, lanes %u CFG1=%08x\n", Command.Arg3 & 0xFF, Config));
      return EFI_SUCCESS;
    }
    MicroSecondDelay (1);
  }
  return EFI_TIMEOUT;
}

STATIC EDKII_UFS_HC_PLATFORM_PROTOCOL mPlatform = {
  EDKII_UFS_HC_PLATFORM_PROTOCOL_VERSION, NULL, PlatformCallback,
  EdkiiUfsCardRefClkFreqObsolete, TRUE, TRUE
};

EFI_STATUS EFIAPI
UmiUfsEntry (EFI_HANDLE ImageHandle, EFI_SYSTEM_TABLE *SystemTable)
{
  EFI_GCD_MEMORY_SPACE_DESCRIPTOR Desc;
  EFI_STATUS Status;
  Status = gDS->GetMemorySpaceDescriptor (UMI_UFS_BASE, &Desc);
  if (EFI_ERROR (Status)) {
    return Status;
  }
  if (Desc.GcdMemoryType == EfiGcdMemoryTypeNonExistent) {
    Status = gDS->AddMemorySpace (EfiGcdMemoryTypeMemoryMappedIo, UMI_UFS_BASE, UMI_UFS_SIZE, EFI_MEMORY_UC);
    if (EFI_ERROR (Status)) {
      return Status;
    }
    Status = gDS->SetMemorySpaceAttributes (UMI_UFS_BASE, UMI_UFS_SIZE, EFI_MEMORY_UC);
    if (EFI_ERROR (Status)) {
      gDS->RemoveMemorySpace (UMI_UFS_BASE, UMI_UFS_SIZE);
      return Status;
    }
  } else if (Desc.GcdMemoryType != EfiGcdMemoryTypeMemoryMappedIo ||
             (Desc.Attributes & EFI_MEMORY_UC) == 0 || UMI_UFS_BASE < Desc.BaseAddress ||
             UMI_UFS_BASE - Desc.BaseAddress > Desc.Length ||
             UMI_UFS_SIZE > Desc.Length - (UMI_UFS_BASE - Desc.BaseAddress)) {
    return EFI_UNSUPPORTED;
  }
  mPath.Vendor.Header.Type = HARDWARE_DEVICE_PATH;
  mPath.Vendor.Header.SubType = HW_VENDOR_DP;
  SetDevicePathNodeLength (&mPath.Vendor.Header, sizeof (VENDOR_DEVICE_PATH));
  CopyMem (&mPath.Vendor.Guid, &mUmiUfsPathGuid, sizeof (EFI_GUID));
  SetDevicePathEndNode (&mPath.End);
  Status = gBS->CreateEvent (EVT_SIGNAL_EXIT_BOOT_SERVICES | EVT_NOTIFY_SIGNAL, TPL_NOTIFY,
                             StopDmaAtExit, NULL, &mExitEvent);
  if (EFI_ERROR (Status)) {
    return Status;
  }
  Status = gBS->InstallMultipleProtocolInterfaces (&mController,
           &gEfiDevicePathProtocolGuid, &mPath,
           &gEdkiiUfsHcPlatformProtocolGuid, &mPlatform,
           &gEdkiiUfsHostControllerProtocolGuid, &mHost, &mControlGuid, &mControl, NULL);
  if (EFI_ERROR (Status)) {
    gBS->CloseEvent (mExitEvent);
  }
  return Status;
}
