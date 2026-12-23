// SPDX-License-Identifier: GPL-2.0-only
#pragma once

// A platform may supply a context bank reserved exclusively for this driver.
// No bank is known to be reserved on Umi. The build generator can set this
// only when the platform owner has established that reservation.
#ifndef UMI_UFS_RESERVED_CONTEXT_BANK
#define UMI_UFS_RESERVED_CONTEXT_BANK 0xFFFFFFFFU
#endif
