// SPDX-License-Identifier: BSD-2-Clause-Patent
#ifndef UMI_RUNTIME_RESET_H
#define UMI_RUNTIME_RESET_H

#include <Uefi.h>

#define UMI_SPMI_CORE       0x0C440000U
#define UMI_SPMI_OWNERSHIP  0x0C40A700U
#define UMI_SPMI_WRITE      0x0C600000U
#define UMI_SPMI_OBSERVER   0x0E600000U
#define UMI_PSHOLD          0x0C264000U
#define UMI_IMEM_COOKIE     0x146BF65CU

EFI_STATUS UmiSpmiFindApid (UINT16 Ppid, BOOLEAN Write, UINTN *Apid);
UINTN UmiResetMmio (UINTN Physical);

#endif
