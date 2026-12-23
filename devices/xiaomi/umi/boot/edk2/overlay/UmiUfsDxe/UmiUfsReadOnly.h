// SPDX-License-Identifier: GPL-2.0-only
#pragma once

// Limit the experimental pass-through to discovery and reads.
STATIC BOOLEAN
UmiUfsReadOnlyCommand (CONST UINT8 *Cdb, UINT8 Length, UINT8 Direction, UINT32 OutBytes, UINT32 InBytes)
{
  if (Cdb == NULL || OutBytes != 0 || Direction == 2) {
    return FALSE;
  }
  if (Cdb[0] == 0x00 && Length == 6) {
    return InBytes == 0;
  }
  if (Direction != 0) {
    return FALSE;
  }
  switch (Cdb[0]) {
    case 0x03: case 0x08: case 0x12: case 0x1A: return Length == 6;
    case 0x25: case 0x28: case 0x5A: return Length == 10;
    case 0xA0: return Length == 12;
    case 0x88: return Length == 16;
    case 0x9E: return Length == 16 && (Cdb[1] & 0x1F) == 0x10;
    default: return FALSE;
  }
}
