#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run the production FDT scanner with real DTBs and synthetic EFI descriptors."""
import argparse
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
CODE = HERE.parents[2] / 'devices/xiaomi/umi/boot/edk2/overlay/LinuxFdtDiag'

DTS = """
/dts-v1/;
/memreserve/ 0xb0000000 0x400000;
/ {
    #address-cells = <2>;
    #size-cells = <2>;
    memory@80000000 { device_type = "memory"; reg = <0 0x80000000 1 0>; };
    reserved-memory {
        #address-cells = <2>;
        #size-cells = <2>;
        ranges;
        ipc@805d0000 { reg = <0 0x805d0000 0 0x20000>; no-map; };
        boot@80700000 { reg = <0 0x80700000 0 0x100000>; no-map; };
        dfps@9e300000 { reg = <0 0x9e300000 0 0x100000>; };
        pool@100000000 { reg = <1 0 0 0x1000>, <1 0x1000 0 0x1000>; reusable; };
        cma@100002000 { reg = <1 0x2000 0 0x1000>; reusable; linux,cma-default; };
        fastrpc { size = <0 0x2000000>; reusable; };
        skip { status = "disabled"; };
    };
};
"""

# EDK2 normally supplies the GUID declarations through AutoGen.h. Link only
# the scanner and its dependencies. Unexpected console access fails the test.
HARNESS = r'''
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
};
static MAP map = { &rows[0].d, sizeof rows, sizeof(ROW) };

// Check one possible fit, without choosing an address for Linux. The fixture's
// third RAM bank starts at 3 GiB. Fixed tuples were checked against this map.
static void check_fastrpc(const void *blob, const MAP *current) {
  int node = fdt_path_offset(blob, "/reserved-memory/fastrpc"), len;
  assert(node >= 0 && !fdt_node_check_compatible(blob, node, "shared-dma-pool"));
  assert(fdt_getprop(blob, node, "reusable", &len) && len == 0);
  assert(!fdt_getprop(blob, node, "reg", &len) && len == -FDT_ERR_NOTFOUND);
  const UINT8 *p = fdt_getprop(blob, node, "size", &len);
  assert(p && len == 8);
  UINT64 bytes = ReadCells(p, 2);
  p = fdt_getprop(blob, node, "alignment", &len);
  assert(p && len == 8);
  UINT64 align = ReadCells(p, 2);
  p = fdt_getprop(blob, node, "alloc-ranges", &len);
  assert(p && len == 16);
  UINT64 base = ReadCells(p, 2), span = ReadCells(p + 8, 2);
  assert(bytes == 0x2000000 && align == 0x400000 && base == 0 && span == 0xffffffff);
  RELAY_CHECK c = {0};
  UINT64 start = 0xc0000000;
  assert(start % align == 0 && start >= base && start + bytes <= base + span);
  assert(CheckPages(current, start, start + bytes, EfiConventionalMemory, &c));
  // A single busy page at the end must invalidate this candidate.
  ROW blocked[] = {ROW_AT(EfiConventionalMemory, start, bytes / 4096 - 1),
                   ROW_AT(EfiBootServicesData, start + bytes - 4096, 1)};
  MAP busy = { &blocked[0].d, sizeof blocked, sizeof(ROW) };
  assert(!CheckPages(&busy, start, start + bytes, EfiConventionalMemory, &c));
  assert(c.MapPage == start + bytes - 4096 && c.MapError[1] == '3');
}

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
  check_fastrpc(blob, &current);
  tree = (TREE){ .Data = blob };
  assert(ScanTree(&previous, &tree, NULL) && tree.Errors == 4);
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
  if (argc == 3) {
    assert(!ScanTree(&map, &tree, NULL));
    return 0;
  }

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
'''


def test(source, wrapper_dtb=None):
    inc = source / 'Mu_Basecore/MdePkg/Include'
    arch = {'x86_64': 'X64', 'aarch64': 'AArch64'}[platform.machine()]
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        harness, exe, blob = (work / name for name in ('audit.c', 'audit', 'input.dtb'))
        harness.write_text(HARNESS)
        subprocess.run(['cc', '-Wall', '-Werror', '-fshort-wchar', '-ffunction-sections', '-Wl,--gc-sections',
                        '-I', source / 'Platforms/Xiaomi/umiLinuxPkg/Library/MemoryMapLib',
                        '-I', source / 'Silicon/Silicium/SiliciumPkg/Include',
                        '-I', source / 'Mu_Basecore/ArmPkg/Include',
                        '-I', CODE, '-I', inc, '-I', inc / arch, harness, CODE / 'RelayBoard.c',
                        '-lfdt', '-o', exe], check=True)
        for before, after in (
            ('', ''),
            ('no-map;', 'no-map; reusable;'),
            ('no-map;', 'no-map = <1>;'),
            ('size = <0 0x2000000>;', ''),
            ('size = <0 0x2000000>;', 'size = <0 0>;'),
            ('0 0x9e300000 0 0x100000', '0xffffffff 0xfffff000 0 0x2000'),
        ):
            subprocess.run(['dtc', '-q', '-I', 'dts', '-O', 'dtb', '-o', blob],
                           input=DTS.replace(before, after, 1), text=True, check=True)
            subprocess.run([exe, blob] + (['invalid'] if before else []), check=True, timeout=5)
        # Both inputs have a zero-sized RAM placeholder. The generated profile
        # also lacks the two reservations present in the tested wrapper.
        static = source / 'Resources/DTBs/umiLinux.dtb'
        subprocess.run([exe, static, 'invalid'], check=True, timeout=5)
        def fill_banks():
            subprocess.run(['fdtput', '-t', 'x', blob, '/memory@80000000', 'reg',
                            '0', '80000000', '0', '3bb00000', '1', '80000000', '1', '0',
                            '0', 'c0000000', '0', 'c0000000'], check=True)

        shutil.copyfile(static, blob)
        fill_banks()
        for name, address, size, nomap in (
            ('ramoops@b0000000', 'b0000000', '400000', True),
            ('dfps-data@9e300000', '9e300000', '100000', False),
        ):
            node = '/reserved-memory/' + name
            subprocess.run(['fdtput', '-p', '-t', 'x', blob, node, 'reg', '0', address, '0', size], check=True)
            if nomap:
                subprocess.run(['fdtput', blob, node, 'no-map'], check=True)
        subprocess.run([exe, blob, 'platform'], check=True, timeout=5)
        if wrapper_dtb:
            shutil.copyfile(wrapper_dtb, blob)
            fill_banks()
            subprocess.run([exe, blob, 'platform'], check=True, timeout=5)
            print('PASS: wrapper DTB with replay RAM banks and unmodified reserved-memory')
    print('PASS: fixed, reusable, CMA, dynamic, MEMRSV, malformed FDT and EFI descriptor boundaries')
    print('PASS: generated Umi table projection covers 21 fixed tuples; historical model reproduces four errors')
    print('PASS: static fastrpc constraints fit a 32 MiB projected window; no live allocation')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware_source', type=Path)
    parser.add_argument('--wrapper-dtb', type=Path, help='also test the static DTB extracted from the RAM wrapper')
    args = parser.parse_args()
    test(args.firmware_source, args.wrapper_dtb)
