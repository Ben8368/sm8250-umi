// SPDX-License-Identifier: GPL-2.0-only
// Stage the payload in RAM. The Linux EFI stub owns ExitBootServices.
#include <Uefi.h>
#include <Guid/LinuxEfiInitrdMedia.h>
#include <Library/BaseMemoryLib.h>
#include <Library/DevicePathLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>
#include <Protocol/BlockIo.h>
#include <Protocol/LoadedImage.h>
#include <Protocol/LoadFile2.h>
#include <Protocol/SimpleFileSystem.h>
#include "LinuxBoot.h"
#include "LinuxPayload.h"

#pragma pack(1)
typedef struct {
  VENDOR_DEVICE_PATH        Vendor;
  EFI_DEVICE_PATH_PROTOCOL  End;
} INITRD_PATH;
#pragma pack()

STATIC INITRD_PATH mPath = {
  { { MEDIA_DEVICE_PATH, MEDIA_VENDOR_DP, { sizeof (VENDOR_DEVICE_PATH), 0 } },
    LINUX_EFI_INITRD_MEDIA_GUID },
  { END_DEVICE_PATH_TYPE, END_ENTIRE_DEVICE_PATH_SUBTYPE, { 4, 0 } }
};

STATIC VOID  *mInitrd;

STATIC EFI_STATUS EFIAPI
LoadInitrd (IN EFI_LOAD_FILE2_PROTOCOL *This, IN EFI_DEVICE_PATH_PROTOCOL *Path,
            IN BOOLEAN BootPolicy, IN OUT UINTN *Size, IN VOID *Buffer OPTIONAL)
{
  if (BootPolicy) {
    return EFI_UNSUPPORTED;
  }

  if ((This == NULL) || (Path == NULL) || (Size == NULL)) {
    return EFI_INVALID_PARAMETER;
  }

  if (!IsDevicePathEnd (Path) || (DevicePathNodeLength (Path) != sizeof (*Path)) || (mInitrd == NULL)) {
    return EFI_NOT_FOUND;
  }

  if ((Buffer == NULL) || (*Size < INITRD_BYTES)) {
    *Size = INITRD_BYTES;
    return EFI_BUFFER_TOO_SMALL;
  }

  CopyMem (Buffer, mInitrd, INITRD_BYTES);
  *Size = INITRD_BYTES;
  Print (L"EFI_RAM2 LoadFile2 delivered %u bytes\r\n", INITRD_BYTES);
  return EFI_SUCCESS;
}

STATIC EFI_LOAD_FILE2_PROTOCOL mProvider = { LoadInitrd };

STATIC VOID
StopProbe (CONST CHAR16 *Reason, EFI_STATUS Status)
{
  Print (L"EFI_RAM2 %s: %r\r\n", Reason, Status);
  for (;;) {
    gBS->Stall (1000000);
  }
}

STATIC VOID
ReleaseReturnedKernel (EFI_HANDLE Child, VOID *ExpectedBase, UINTN ExpectedSize)
{
  EFI_HANDLE                 *Handles;
  EFI_LOADED_IMAGE_PROTOCOL  *Current;
  EFI_STATUS                 Status;
  UINTN                      Count, Index;

  // Mu_Basecore cfb9372 leaves a loaded image behind on pre-entry failure,
  // but releases a returning application even when both return the same error.
  // Enumerate live handles before making any call on the former child handle.
  Status = gBS->LocateHandleBuffer (ByProtocol, &gEfiLoadedImageProtocolGuid, NULL, &Count, &Handles);
  if (Status == EFI_NOT_FOUND) {
    return;
  }

  if (EFI_ERROR (Status)) {
    StopProbe (L"image cleanup lookup failed", Status);
  }

  for (Index = 0; Index < Count; Index++) {
    if (Handles[Index] != Child) {
      continue;
    }

    Status = gBS->HandleProtocol (Handles[Index], &gEfiLoadedImageProtocolGuid, (VOID **)&Current);
    if (EFI_ERROR (Status)) {
      StopProbe (L"image cleanup identity failed", Status);
    }

    // Compare the original image identity without retaining a freed protocol pointer.
    if ((Current->ImageBase == ExpectedBase) && (Current->ImageSize == ExpectedSize)) {
      Status = gBS->UnloadImage (Handles[Index]);
      if (EFI_ERROR (Status)) {
        StopProbe (L"image cleanup failed", Status);
      }
    }

    break;
  }

  FreePool (Handles);
}

// Input SHA-256 is checked by the host packer. These CRCs only catch
// accidental corruption or mixing builds between packaging and RAM reads.
STATIC EFI_STATUS
ReadPayload (EFI_FILE_PROTOCOL *Root, CHAR16 *Name, UINTN Bytes, UINT32 Expected, VOID **Data)
{
  EFI_FILE_PROTOCOL  *File;
  EFI_STATUS         Status;
  UINTN              Count;
  UINT32             Crc;
  UINT8              Extra;

  Status = Root->Open (Root, &File, Name, EFI_FILE_MODE_READ, 0);
  if (EFI_ERROR (Status)) {
    return Status;
  }

  *Data = AllocatePages (EFI_SIZE_TO_PAGES (Bytes));
  if (*Data == NULL) {
    File->Close (File);
    return EFI_OUT_OF_RESOURCES;
  }

  Count = Bytes;
  Status = File->Read (File, &Count, *Data);
  if (!EFI_ERROR (Status) && (Count == Bytes)) {
    Count = 1;
    Status = File->Read (File, &Count, &Extra);
    if (!EFI_ERROR (Status) && (Count == 0)) {
      Status = gBS->CalculateCrc32 (*Data, Bytes, &Crc);
      if (!EFI_ERROR (Status) && (Crc == Expected)) {
        File->Close (File);
        return EFI_SUCCESS;
      }
    }
  }

  File->Close (File);
  FreePages (*Data, EFI_SIZE_TO_PAGES (Bytes));
  *Data = NULL;
  return EFI_COMPROMISED_DATA;
}

STATIC EFI_STATUS
StageKernel (EFI_HANDLE Parent, EFI_HANDLE Device, EFI_HANDLE *Child)
{
  EFI_SIMPLE_FILE_SYSTEM_PROTOCOL  *Fs;
  EFI_FILE_PROTOCOL                *Root;
  EFI_DEVICE_PATH_PROTOCOL         *Path;
  EFI_STATUS                       Status;
  VOID                             *Kernel;

  Status = gBS->HandleProtocol (Device, &gEfiSimpleFileSystemProtocolGuid, (VOID **)&Fs);
  if (EFI_ERROR (Status)) {
    return Status;
  }

  Status = Fs->OpenVolume (Fs, &Root);
  if (EFI_ERROR (Status)) {
    return Status;
  }

  Status = ReadPayload (Root, L"\\INITRD.GZ", INITRD_BYTES, INITRD_CRC, &mInitrd);
  if (!EFI_ERROR (Status)) {
    Status = ReadPayload (Root, L"\\LINUX.EFI", KERNEL_BYTES, KERNEL_CRC, &Kernel);
  }

  Root->Close (Root);
  if (EFI_ERROR (Status)) {
    return Status;
  }

  Path = FileDevicePath (Device, L"\\LINUX.EFI");
  if (Path == NULL) {
    Status = EFI_OUT_OF_RESOURCES;
  } else {
    Status = gBS->LoadImage (FALSE, Parent, Path, Kernel, KERNEL_BYTES, Child);
    FreePool (Path);
  }

  FreePages (Kernel, EFI_SIZE_TO_PAGES (KERNEL_BYTES));
  return Status;
}

EFI_STATUS
LaunchProbe (EFI_HANDLE Parent, EFI_HANDLE Device, CHAR16 *Options, UINT32 OptionsSize,
             EFI_STATUS (*Audit)(VOID), EFI_STATUS (EFIAPI *Quiesce)(VOID), BOOLEAN RequireOuter)
{
  EFI_STATUS                 Status, Removed;
  LINUX_TREE                 Tree = { 0 };
  EFI_HANDLE                 Provider = NULL, Child = NULL, Existing;
  EFI_LOADED_IMAGE_PROTOCOL  *Image;
  VOID                       *KernelBase = NULL;
  UINTN                      KernelSize = 0;
  EFI_DEVICE_PATH_PROTOCOL   *Path = &mPath.Vendor.Header;
  CONST CHAR16               *Stage = L"initrd provider check";

  // Do not let another provider serve the outer FAT or a stale initramfs.
  Status = gBS->LocateDevicePath (&gEfiLoadFile2ProtocolGuid, &Path, &Existing);
  if (Status != EFI_NOT_FOUND) {
    return EFI_ALREADY_STARTED;
  }

  Print (L"EFI_RAM2 reading LINUX.EFI and INITRD.GZ\r\n");
#ifdef PAYLOAD_ID
  Print (L"EFI_RAM2 payload %s\r\n", PAYLOAD_ID);
#endif
  Stage = L"payload staging or LoadImage";
  Status = StageKernel (Parent, Device, &Child);
  if (EFI_ERROR (Status)) {
    goto Done;
  }

  Stage = L"loaded image";
  Status = gBS->HandleProtocol (Child, &gEfiLoadedImageProtocolGuid, (VOID **)&Image);
  if (EFI_ERROR (Status)) {
    goto Done;
  }

  Image->LoadOptions = Options;
  Image->LoadOptionsSize = OptionsSize;
  Stage = L"LoadFile2 install";
  Status = gBS->InstallMultipleProtocolInterfaces (
                  &Provider, &gEfiDevicePathProtocolGuid, &mPath,
                  &gEfiLoadFile2ProtocolGuid, &mProvider, NULL);
  if (EFI_ERROR (Status)) {
    goto Done;
  }

  Stage = L"pre-start audit";
  Status = Audit ();
  if (!EFI_ERROR (Status)) {
    Stage = L"Linux FDT copy";
    Status = PublishLinuxTree (&Tree, RequireOuter);
  }

  if (!EFI_ERROR (Status) && Quiesce != NULL) {
    Stage = L"storage quiesce";
    Status = Quiesce ();
  }

  if (!EFI_ERROR (Status)) {
    Stage = L"StartImage returned";
    Print (L"EFI_RAM2 StartImage\r\n");
    KernelBase = Image->ImageBase;
    KernelSize = Image->ImageSize;
    Status = gBS->StartImage (Child, NULL, NULL);
    ReleaseReturnedKernel (Child, KernelBase, KernelSize);
    Child = NULL;
    if (!EFI_ERROR (Status)) {
      Status = EFI_ABORTED;
    }
  }

  Removed = RestoreLinuxTree (&Tree);
  if (EFI_ERROR (Removed)) {
    StopProbe (L"FDT cleanup failed", Removed);
  }

  Removed = gBS->UninstallMultipleProtocolInterfaces (
                   Provider, &gEfiDevicePathProtocolGuid, &mPath,
                   &gEfiLoadFile2ProtocolGuid, &mProvider, NULL);
  if (EFI_ERROR (Removed)) {
    // Never return to the boot manager with a dangling LoadFile2 callback.
    StopProbe (L"provider cleanup failed", Removed);
  }

Done:
  if (Child != NULL) {
    gBS->UnloadImage (Child);
  }

  if (mInitrd != NULL) {
    FreePages (mInitrd, EFI_SIZE_TO_PAGES (INITRD_BYTES));
    mInitrd = NULL;
  }

  Print (L"EFI_RAM2 stopped at %s: %r\r\n", Stage, Status);
  return Status;
}
