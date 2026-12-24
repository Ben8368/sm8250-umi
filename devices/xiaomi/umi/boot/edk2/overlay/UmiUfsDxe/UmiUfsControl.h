// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include <Uefi.h>

#define UMI_UFS_CONTROL_GUID \
  { 0xb60d96ad, 0xf021, 0x43ec, { 0xa3, 0x86, 0x1b, 0x92, 0x50, 0xa7, 0xc8, 0x34 } }

typedef struct {
  // EFI_NOT_STARTED means that the controller was never adopted.
  EFI_STATUS (EFIAPI *Stop) (VOID);
} UMI_UFS_CONTROL_PROTOCOL;
