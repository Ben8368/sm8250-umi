// SPDX-License-Identifier: GPL-2.0-only
#pragma once

#define UMI_SURVEY_MAX_GROUPS  128U

// Only the architected 128 stream-matching groups are safe to enumerate.
STATIC BOOLEAN
UmiSurveyLayout (UINT32 Id0, UINT32 Cr0, UINT32 *Count)
{
  UINT32 Groups = Id0 & 0xFFU;
  if (Count == NULL || Id0 == 0xFFFFFFFFU || (Id0 & (1U << 27)) == 0 ||
      (Cr0 & 8U) != 0 || Groups == 0 || Groups > UMI_SURVEY_MAX_GROUPS) {
    return FALSE;
  }
  *Count = Groups;
  return TRUE;
}

STATIC BOOLEAN
UmiSurveyMatches (UINT32 Smr, UINT32 Sid)
{
  UINT32 Mask = (Smr >> 16) & 0x7FFFU;
  return (Smr & 0x80000000U) != 0 && ((Smr ^ Sid) & 0x7FFFU & ~Mask) == 0;
}
