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
