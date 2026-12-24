// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include <Uefi.h>

typedef struct {
  VOID  *Original;
  VOID  *Copy;
} LINUX_TREE;

EFI_STATUS
PublishLinuxTree (LINUX_TREE *Tree, BOOLEAN RequireOuter);

EFI_STATUS
RestoreLinuxTree (LINUX_TREE *Tree);

EFI_STATUS
LaunchProbe (EFI_HANDLE Parent, EFI_HANDLE Device, CHAR16 *Options, UINT32 OptionsSize,
             EFI_STATUS (*Audit)(VOID), EFI_STATUS (EFIAPI *Quiesce)(VOID), BOOLEAN RequireOuter);
