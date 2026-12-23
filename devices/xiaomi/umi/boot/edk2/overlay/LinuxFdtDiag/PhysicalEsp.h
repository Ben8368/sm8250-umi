// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include "LinuxEsp.h"

// Require a UFS transport node before the selected GPT partition.
STATIC EFI_STATUS
CheckPhysicalEspPath (EFI_DEVICE_PATH_PROTOCOL *Path)
{
  EFI_DEVICE_PATH_PROTOCOL *Node;
  UINTN                    Count;
  BOOLEAN                  Ufs;

  if (EFI_ERROR (CheckNativeEspPath (Path))) {
    return EFI_UNSUPPORTED;
  }

  Ufs = FALSE;
  for (Node = Path, Count = 0; Count < 256 && !IsDevicePathEnd (Node); Count++) {
    if (DevicePathType (Node) == MESSAGING_DEVICE_PATH &&
        DevicePathSubType (Node) == MSG_UFS_DP) {
      if (Ufs || DevicePathNodeLength (Node) != sizeof (UFS_DEVICE_PATH)) {
        return EFI_COMPROMISED_DATA;
      }
      Ufs = TRUE;
    }
    if (DevicePathType (Node) == MEDIA_DEVICE_PATH &&
        DevicePathSubType (Node) == MEDIA_HARDDRIVE_DP) {
      return Ufs ? EFI_SUCCESS : EFI_UNSUPPORTED;
    }
    Node = NextDevicePathNode (Node);
  }
  return EFI_UNSUPPORTED;
}
