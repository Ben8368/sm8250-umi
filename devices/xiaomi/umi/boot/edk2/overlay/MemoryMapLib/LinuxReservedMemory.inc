// SPDX-License-Identifier: BSD-2-Clause-Patent
// Umi fixed no-map gaps from the ABL/EFI v3 audit on 2026-12-22.
// Add reserved resource HOBs only. Do not map or access these ranges.
// Existing IPC SHM, MPSS EFS, BOOT INFO and TZApps rows remain intact.
  {"FDT no-map 80000000", 0x80000000, 0x5d0000, HobOnlyNoCacheSetting, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},
  {"FDT no-map 805f0000", 0x805f0000, 0x10000, HobOnlyNoCacheSetting, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},
  {"FDT no-map 80800000", 0x80800000, 0x60000, HobOnlyNoCacheSetting, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},
  {"FDT no-map 80b00000", 0x80b00000, 0x1900000, HobOnlyNoCacheSetting, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},
