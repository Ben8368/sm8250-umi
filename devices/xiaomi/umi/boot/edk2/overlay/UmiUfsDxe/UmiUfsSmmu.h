// SPDX-License-Identifier: GPL-2.0-only
#pragma once

// ARM MMU-500 stream matching. Extended IDs are rejected by the caller.
STATIC BOOLEAN
UmiSmmuMatches (UINT32 Smr, UINT32 Sid)
{
  UINT32 Mask = (Smr >> 16) & 0x7FFF;
  return (Smr & 0x80000000U) != 0 && ((Smr ^ Sid) & 0x7FFF & ~Mask) == 0;
}

STATIC BOOLEAN
UmiSmmuBypass (UINT32 S2cr)
{
  return ((S2cr >> 16) & 3) == 1;
}

// U-Boot's qcom-hyp-smmu treats the reset type or a disabled stage-1 bank
// with VMID 0xff as available. This is a heuristic, not proof of ownership.
STATIC BOOLEAN
UmiSmmuBankLooksIdle (UINT32 Cbar)
{
  return (Cbar & 0x30000U) == 0 ||
         ((Cbar & 0x30000U) == 0x10000U && (Cbar & 0xFFU) == 0xFFU);
}
