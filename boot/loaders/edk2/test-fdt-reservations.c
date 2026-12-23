// SPDX-License-Identifier: GPL-2.0-only
// Host harness for the production scanner. EDK2 normally supplies the GUIDs
// through AutoGen.h. Unexpected console access fails the test.
#include <PiDxe.h>
extern EFI_GUID gEfiHobListGuid, gSiliciumEntryArgHobGuid;
#include "LinuxFdtDiag.c"
#include <libfdt.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

BOOLEAN gDiagQuiet;
EFI_SYSTEM_TABLE *gST;
EFI_BOOT_SERVICES *gBS;
VOID EFIAPI DiagPrint (CONST CHAR16 *fmt, ...) { abort(); }
VOID DiagConsolePage (VOID) { abort(); }
INTN EFIAPI CompareMem(CONST VOID *a, CONST VOID *b, UINTN n) { return memcmp(a, b, n); }
UINT32 EFIAPI ReadUnaligned32(CONST VOID *p) { UINT32 x; memcpy(&x, p, 4); return x; }
UINT64 EFIAPI LShiftU64(UINT64 x, UINTN n) { return x << n; }
UINT32 EFIAPI Fdt32ToCpu(UINT32 x) { return fdt32_to_cpu(x); }
CONST VOID * EFIAPI FdtGetProp(CONST VOID *f, INT32 n, CONST CHAR8 *k, INT32 *l) {
  return fdt_getprop(f, n, k, l);
}
CONST CHAR8 * EFIAPI FdtGetName(CONST VOID *f, INT32 n, INT32 *l) { return fdt_get_name(f,n,l); }
INT32 EFIAPI FdtPathOffset(CONST VOID *f, CONST CHAR8 *s) { return fdt_path_offset(f,s); }
INT32 EFIAPI FdtFirstSubnode(CONST VOID *f, INT32 n) { return fdt_first_subnode(f,n); }
INT32 EFIAPI FdtNextSubnode(CONST VOID *f, INT32 n) { return fdt_next_subnode(f,n); }
INT32 EFIAPI FdtAddressCells(CONST VOID *f, INT32 n) { return fdt_address_cells(f,n); }
INT32 EFIAPI FdtSizeCells(CONST VOID *f, INT32 n) { return fdt_size_cells(f,n); }
INTN EFIAPI FdtGetNumberOfReserveMapEntries(CONST VOID *f) { return fdt_num_mem_rsv(f); }
INTN EFIAPI FdtGetReserveMapEntry(CONST VOID *f, INTN i, UINT64 *a, UINT64 *s) {
  return fdt_get_mem_rsv(f,i,(uint64_t *)a,(uint64_t *)s);
}

typedef struct { EFI_MEMORY_DESCRIPTOR d; UINT64 padding; } ROW;
#define ROW_AT(t,a,p) { .d = { .Type=t, .PhysicalStart=a, .NumberOfPages=p } }
static ROW rows[] = {
  ROW_AT(EfiReservedMemoryType, 0x805e0000, 16),
  ROW_AT(EfiReservedMemoryType, 0x805d0000, 16),
  ROW_AT(EfiReservedMemoryType, 0x80700000, 256),
  ROW_AT(EfiBootServicesData, 0x9e300000, 256),
  ROW_AT(EfiBootServicesData, 0x100000000ULL, 3),
  ROW_AT(EfiReservedMemoryType, 0xb0000000, 1024),
  ROW_AT(EfiConventionalMemory, 0xc1000000, 4096),
  ROW_AT(EfiConventionalMemory, 0xc0000000, 4096),
};
static MAP map = { &rows[0].d, sizeof rows, sizeof(ROW) };

// Project PEI resource/allocation HOBs from the actual generated board table.
// This host model does not execute DXE or prove GetMemoryMap() on a handset.
#include "MemoryMapLib.c"
static void check_platform(const void *blob) {
  EFI_MEMORY_REGION_DESCRIPTOR *regions;
  UINT8 count;
  ROW projected[128] = {0}, historical[128] = {0};
  UINTN used = 0, old_used = 0, additions = 0;
  GetMemoryMap(&regions, &count);
  assert(count < 128);
  for (UINTN i = 0; i < count; ++i) {
    EFI_MEMORY_REGION_DESCRIPTOR *r = &regions[i];
    assert(r->Length && !(r->Address & 4095) && !(r->Length & 4095));
    for (UINTN j = 0; j < i && r->Address >= 0x80000000; ++j) {
      assert(r->Address >= regions[j].Address + regions[j].Length ||
             regions[j].Address >= r->Address + r->Length);
    }
    if (r->HobOption == NoHob || (r->ResourceType != SYS_MEM && r->ResourceType != MEM_RES)) continue;
    ROW row = { .d = { .Type = r->ResourceType == MEM_RES ? Reserv : r->MemoryType,
                       .PhysicalStart = r->Address, .NumberOfPages = r->Length / 4096 } };
    projected[used++] = row;
    if (!strncmp(r->Name, "FDT no-map ", 11)) {
      assert(r->HobOption == HobOnlyNoCacheSetting && r->ResourceType == MEM_RES);
      assert(r->MemoryType == Reserv);
      ++additions;
    } else {
      if (!strcmp(r->Name, "Display DFPS")) {
        assert(r->ResourceType == SYS_MEM && r->MemoryType == BsData);
        assert(r->HobOption == AddMem && r->ArmAttributes == WRITE_THROUGH_XN);
        row.d.Type = Reserv;
      }
      historical[old_used++] = row;
    }
  }
  assert(additions == 4);
  MAP current = { &projected[0].d, used * sizeof(ROW), sizeof(ROW) };
  MAP previous = { &historical[0].d, old_used * sizeof(ROW), sizeof(ROW) };
  TREE tree = { .Data = blob };
  assert(ScanTree(&current, &tree, NULL));
  if (tree.Banks != 3 || tree.Fixed != 21 || tree.Dynamic != 1 || tree.MemRsv != 0)
    fprintf(stderr, "platform counts: banks=%u fixed=%u dynamic=%llu memrsv=%u\n",
            (unsigned)tree.Banks, (unsigned)tree.Fixed,
            (unsigned long long)tree.Dynamic, (unsigned)tree.MemRsv);
  assert(tree.Banks == 3 && tree.Fixed == 21 && tree.Dynamic == 1 && tree.MemRsv == 0);
  assert(tree.Errors == 0 && tree.Cover[0] == NoMap && tree.Cover[1] == NoMap);
  assert(tree.Rpc.Matches && tree.Rpc.Found && tree.Rpc.Candidate == 0x98c00000);
  printf("Projected first fastrpc window: [%llx,%llx)\n", (unsigned long long)tree.Rpc.Candidate,
         (unsigned long long)(tree.Rpc.Candidate + RPC_BYTES));
  // Model a busy DXE heap. The v4 handset chose low RAM, but its frame
  // did not identify which pages disqualified the earlier candidates.
  for (UINTN i = 0; i < used; ++i) {
    if (projected[i].d.PhysicalStart == 0x98900000) projected[i].d.Type = EfiBootServicesData;
  }
  tree = (TREE){ .Data = blob };
  assert(ScanTree(&current, &tree, NULL) && tree.Errors == 0);
  assert(tree.Rpc.Found && tree.Rpc.Candidate == 0xc0000000);
  tree = (TREE){ .Data = blob };
  assert(ScanTree(&previous, &tree, NULL) && tree.Errors == 4);
}

static void check_dynamic(const void *blob, BOOLEAN found, UINT64 start) {
  TREE tree = { .Data=blob };
  assert(ScanTree(&map, &tree, NULL));
  assert(tree.Rpc.Matches && tree.Rpc.Found == found);
  if (found) assert(tree.Rpc.Candidate == start);
}

static void check_windows(const void *blob) {
  // Unsorted adjacent descriptors, a missing final page, overlap and protection.
  check_dynamic(blob, TRUE, 0xc0000000);
  rows[6].d.NumberOfPages--;
  check_dynamic(blob, FALSE, 0);
  rows[6].d.NumberOfPages++;
  rows[7].d.NumberOfPages++;
  check_dynamic(blob, FALSE, 0);
  rows[7].d.NumberOfPages--;
  rows[6].d.Attribute = EFI_MEMORY_RUNTIME;
  check_dynamic(blob, FALSE, 0);
  rows[6].d.Attribute = 0;
  rows[6].d.Type = EfiBootServicesData;
  check_dynamic(blob, FALSE, 0);
  // Retry at the next alignment boundary after a busy first page.
  rows[6] = (ROW)ROW_AT(EfiBootServicesData, 0xc0000000, 1);
  rows[7] = (ROW)ROW_AT(EfiConventionalMemory, 0xc0001000, 9215);
  check_dynamic(blob, TRUE, 0xc0400000);
  // Last legal aligned window, then shift just past the exclusive limit.
  rows[7] = (ROW)ROW_AT(EfiConventionalMemory, 0xfdc00000, 8192);
  check_dynamic(blob, TRUE, 0xfdc00000);
  rows[7].d.PhysicalStart += 0x400000;
  check_dynamic(blob, FALSE, 0);
}

static void check(const void *blob, UINT32 errors) {
  TREE tree = { .Data=blob };
  assert(ScanTree(&map, &tree, NULL));
  assert(tree.Banks == 1 && tree.Fixed == 6 && tree.Dynamic == 1 && tree.MemRsv == 1);
  assert(tree.Cover[0] == NoMap && tree.Cover[1] == NoMap && tree.Errors == errors);
}

int main(int argc, char **argv) {
  static UINT64 blob[131072];
  FILE *in = fopen(argv[1], "rb");
  assert(in);
  size_t size = fread(blob, 1, sizeof blob, in);
  assert(!fdt_check_full(blob, size));
  fclose(in);
  TREE tree = { .Data=blob };
  if (argc == 3 && !strcmp(argv[2], "platform")) {
    check_platform(blob);
    return 0;
  }
  if (argc == 3 && !strcmp(argv[2], "wrapper")) {
    check_platform(blob);
    tree.ValidRanges = TRUE;
    assert(RelayTreeError(&tree) == NULL);
    return 0;
  }
  if (argc == 3 && !strcmp(argv[2], "invalid")) {
    assert(!ScanTree(&map, &tree, NULL));
    return 0;
  }
  if (argc == 3) {
    assert(ScanTree(&map, &tree, NULL) && !tree.Rpc.Found);
    if (!strcmp(argv[2], "missing")) assert(tree.Dynamic == 0);
    else if (!strcmp(argv[2], "multiple")) assert(tree.Dynamic == 2);
    else if (!strcmp(argv[2], "constraints")) assert(tree.Dynamic == 1 && !tree.Rpc.Matches);
    else assert(!strcmp(argv[2], "blocked") && tree.Rpc.Matches);
    return 0;
  }

  check_windows(blob);
  check(blob, 0);
  rows[3].d.Type = EfiReservedMemoryType;
  check(blob, 1); // ordinary fixed tuple
  rows[4].d.Type = EfiConventionalMemory;
  check(blob, 4); // both reusable tuples and the default CMA pool
  rows[5].d.Type = EfiBootServicesData;
  check(blob, 5); // stub loses the header reservation
  rows[0].d.Type = EfiBootServicesData;
  check(blob, 6);
  RELAY_CHECK c = { 0 };
  assert(!CheckPages(&map, 0x805dffff, 0x805e0001, EfiReservedMemoryType, &c));
  assert(c.MapPage == 0x805e0000 && c.MapType == EfiBootServicesData && c.MapError[1] == '3');
  rows[0].d.PhysicalStart += 4096;
  assert(!CheckPages(&map, 0x805dffff, 0x805e0001, EfiReservedMemoryType, &c));
  assert(c.MapPage == 0x805e0000 && c.MapError[1] == '1');
  rows[0].d.PhysicalStart -= 8192;
  assert(!CheckPages(&map, 0x805d0000, 0x805e0000, EfiReservedMemoryType, &c));
  assert(c.MapPage == 0x805df000 && c.MapError[1] == '2');
  rows[0].d.NumberOfPages = MAX_UINT64;
  assert(!CheckPages(&map, 0x805d0000, MAX_UINT64, EfiReservedMemoryType, &c));
  assert(c.MapError[1] == '4');
  return 0;
}
