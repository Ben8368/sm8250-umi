// SPDX-License-Identifier: GPL-2.0-only
#include <PiDxe.h>
#include <Guid/Fdt.h>
#include <Library/BaseLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/FdtLib.h>
#include <Library/HobLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>
#include "LandscapeConsole.h"
#include "RelayBoard.h"
#include "UmiBoardMemory.h"

BOOLEAN (*gDiagSeal)(CONST RELAY_CHECK *, BOOLEAN);

#define BOOT_START  0xA0000000ULL
#define BOOT_END    0xB0000000ULL
#define MAX_FDT     SIZE_2MB
#define PAGE_RANGES 8

typedef struct {
  EFI_MEMORY_DESCRIPTOR  *Map;
  UINTN                  Size;
  UINTN                  Stride;
} MAP;

typedef enum {
  NoMatch, Partial, Static, NoMap
} COVERAGE;

typedef struct {
  UINT64   Alignment;
  UINT64   Base;
  UINT64   Span;
  UINT64   Candidate;
  BOOLEAN  Parsed;
  BOOLEAN  Matches;
  BOOLEAN  Found;
} RPC_REQUEST;

typedef struct {
  CONST VOID  *Data;
  UINT32      Size;
  UINT32      Crc;
  UINTN       Banks;
  COVERAGE    Cover[2];
  BOOLEAN     ValidRanges;
  UINT32      Fixed;
  UINT32      Dynamic;
  UINT32      MemRsv;
  UINT32      Errors;
  RPC_REQUEST Rpc;
} TREE;

STATIC CONST struct {
  UINT64  Start;
  UINT64  End;
} mTargets[] = {
  { 0x805D0000, 0x805F0000 }, // IPC SHM
  { 0x80700000, 0x80800000 }  // BOOT INFO
};

STATIC BOOLEAN
ReadMap (OUT MAP *Map)
{
  EFI_STATUS  Status;
  UINTN       Key;
  UINT32      Version;

  Status = gBS->GetMemoryMap (&Map->Size, NULL, &Key, &Map->Stride, &Version);
  if ((Status != EFI_BUFFER_TOO_SMALL) || (Map->Stride < sizeof (EFI_MEMORY_DESCRIPTOR)) ||
      (Map->Stride > SIZE_4KB) || (Map->Size > SIZE_1MB)) {
    return FALSE;
  }

  Map->Size += 8 * Map->Stride;
  Status = gBS->AllocatePool (EfiLoaderData, Map->Size, (VOID **)&Map->Map);
  if (EFI_ERROR (Status)) {
    return FALSE;
  }

  Status = gBS->GetMemoryMap (&Map->Size, Map->Map, &Key, &Map->Stride, &Version);
  return !EFI_ERROR (Status) && (Map->Stride >= sizeof (EFI_MEMORY_DESCRIPTOR)) &&
         (Map->Stride % sizeof (UINT64) == 0) && (Map->Size % Map->Stride == 0);
}

STATIC BOOLEAN
Readable (IN CONST MAP *Map, IN UINT64 Start, IN UINT64 Size)
{
  CONST EFI_MEMORY_DESCRIPTOR  *Desc;
  UINTN                        Offset;
  UINT64                       End;

  for (Offset = 0; Offset < Map->Size; Offset += Map->Stride) {
    Desc = (CONST VOID *)((CONST UINT8 *)Map->Map + Offset);
    // This FD identity-maps the reserved boot window as RAM. Outside it,
    // refuse reserved/unknown/MMIO descriptors rather than dereference them.
    if ((!((Desc->Type == EfiReservedMemoryType) && (Start >= BOOT_START) &&
            (Start < BOOT_END) && (Size <= BOOT_END - Start)) &&
         (Desc->Type != EfiACPIReclaimMemory) &&
         ((Desc->Type < EfiLoaderCode) || (Desc->Type > EfiConventionalMemory))) ||
        ((Desc->Attribute & EFI_MEMORY_RP) != 0) ||
        (Desc->NumberOfPages > ((MAX_UINT64 - Desc->PhysicalStart) >> EFI_PAGE_SHIFT))) {
      continue;
    }

    End = Desc->PhysicalStart + LShiftU64 (Desc->NumberOfPages, EFI_PAGE_SHIFT);
    if ((Start >= Desc->PhysicalStart) && (Start < End) && (Size <= End - Start)) {
      return TRUE;
    }
  }

  return FALSE;
}

// Walk descriptor boundaries rather than iterating over an untrusted page count.
// Any byte in a page requires the entire page. Do not assume a sorted map.
STATIC BOOLEAN
CheckPages (IN CONST MAP *Map, IN UINT64 Start, IN UINT64 End, IN EFI_MEMORY_TYPE Expected,
            OUT RELAY_CHECK *Check)
{
  CONST EFI_MEMORY_DESCRIPTOR  *Desc;
  UINTN                        Offset;
  UINT64                       Next, Limit;
  UINT32                       Matches;

  if (Start >= End) {
    Check->MapError = L"M4-invalid";
    return FALSE;
  }

  Check->MapError = NULL;
  Start &= ~(UINT64)EFI_PAGE_MASK;
  while (Start < End) {
    Next = End;
    Matches = 0;
    Check->MapPage = Start;
    Check->MapType = 0;
    for (Offset = 0; Offset < Map->Size; Offset += Map->Stride) {
      Desc = (CONST VOID *)((CONST UINT8 *)Map->Map + Offset);
      if (((Desc->PhysicalStart & EFI_PAGE_MASK) != 0) || (Desc->NumberOfPages == 0) ||
          (Desc->NumberOfPages > ((MAX_UINT64 - Desc->PhysicalStart) >> EFI_PAGE_SHIFT))) {
        Check->MapError = L"M4-invalid";
        return FALSE;
      }

      if (Desc->PhysicalStart > Start) {
        Next = MIN (Next, Desc->PhysicalStart);
        continue;
      }

      Limit = Desc->PhysicalStart + (Desc->NumberOfPages << EFI_PAGE_SHIFT);
      if (Start < Limit) {
        if ((Expected == EfiConventionalMemory) &&
            ((Desc->Attribute & (EFI_MEMORY_RUNTIME | EFI_MEMORY_SP | EFI_MEMORY_RP | EFI_MEMORY_RO)) != 0)) {
          Check->MapError = L"M5-attributes";
          return FALSE;
        }

        ++Matches;
        Check->MapType = Desc->Type;
        Next = MIN (Next, Limit);
      }
    }

    if ((Matches != 1) || (Check->MapType != Expected)) {
      Check->MapError = (Matches == 0) ? L"M1-gap" : (Matches > 1) ? L"M2-overlap" : L"M3-type";
      return FALSE;
    }

    Start = Next;
  }

  return TRUE;
}

STATIC CONST CHAR16 *
Inspect (IN CONST MAP *Map, IN UINT64 Address, IN BOOLEAN Abl, OUT TREE *Tree)
{
  CONST VOID  *Data;
  UINT32      Size;

  if ((Address == 0) || ((Address & 7) != 0) ||
      (Abl && ((Address < BOOT_START) || (Address > BOOT_END - sizeof (FDT_HEADER)))) ||
      !Readable (Map, Address, sizeof (FDT_HEADER))) {
    return L"unreadable address";
  }

  Data = (CONST VOID *)(UINTN)Address;
  Size = FdtTotalSize (Data);
  if ((Size < sizeof (FDT_HEADER)) || (Size > MAX_FDT) ||
      (Abl && (Size > BOOT_END - Address)) || !Readable (Map, Address, Size) ||
      (FdtCheckHeader (Data) != 0)) {
    return L"invalid/unmapped FDT";
  }

  if (EFI_ERROR (gBS->CalculateCrc32 ((VOID *)Data, Size, &Tree->Crc))) {
    return L"CRC32 failed";
  }

  Tree->Data = Data;
  Tree->Size = Size;
  return L"header OK";
}

STATIC BOOLEAN
NextPageKey (OUT EFI_INPUT_KEY *Key)
{
  UINTN          Event;

  if ((Key == NULL) || (gST->ConIn == NULL) || (gST->ConIn->WaitForKey == NULL)) {
    return FALSE;
  }

  if (EFI_ERROR (gBS->WaitForEvent (1, &gST->ConIn->WaitForKey, &Event))) {
    return FALSE;
  }

  return !EFI_ERROR (gST->ConIn->ReadKeyStroke (gST->ConIn, Key));
}

STATIC BOOLEAN
NextPage (VOID)
{
  EFI_INPUT_KEY  Key;
  return NextPageKey (&Key);
}

STATIC BOOLEAN
Enabled (IN CONST VOID *Fdt, IN INT32 Node)
{
  INT32  Length;

  FdtGetProp (Fdt, Node, "status", &Length);
  return (Length == -FDT_ERR_NOTFOUND) || PropertyEquals (Fdt, Node, "status", "okay", 5) ||
         PropertyEquals (Fdt, Node, "status", "ok", 3);
}

STATIC UINT64
ReadCells (IN CONST UINT8 *Data, IN INT32 Cells)
{
  UINT64  Value;

  Value = Fdt32ToCpu (ReadUnaligned32 ((CONST VOID *)Data));
  if (Cells == 2) {
    Value = LShiftU64 (Value, 32) | Fdt32ToCpu (ReadUnaligned32 ((CONST VOID *)(Data + 4)));
  }

  return Value;
}

STATIC VOID
ReadRpc (IN CONST VOID *Fdt, IN INT32 Node, IN UINT64 Size, IN BOOLEAN Reuse,
         IN BOOLEAN Cma, OUT RPC_REQUEST *Rpc)
{
  CONST UINT8  *Data;
  CONST CHAR8  *Name;
  INT32        Length;

  Rpc->Matches = FALSE;
  Name = FdtGetName (Fdt, Node, &Length);
  if ((Name == NULL) || (Length != 7) || (CompareMem (Name, "fastrpc", 7) != 0) ||
      (FdtAddressCells (Fdt, 0) != 2) || (FdtSizeCells (Fdt, 0) != 2)) {
    return;
  }

  Data = FdtGetProp (Fdt, Node, "alignment", &Length);
  if ((Data == NULL) || (Length != 8)) {
    return;
  }

  Rpc->Alignment = ReadCells (Data, 2);
  Data = FdtGetProp (Fdt, Node, "alloc-ranges", &Length);
  if ((Data == NULL) || (Length != 16)) {
    return;
  }

  Rpc->Base = ReadCells (Data, 2);
  Rpc->Span = ReadCells (Data + 8, 2);
  Rpc->Parsed = TRUE;
  Rpc->Matches = Reuse && !Cma && (Size == RPC_BYTES) && (Rpc->Alignment == RPC_ALIGN) &&
                 (Rpc->Base == 0) && (Rpc->Span == RPC_LIMIT) &&
                 PropertyEquals (Fdt, Node, "compatible", "shared-dma-pool", sizeof ("shared-dma-pool"));
}

// One flag per aligned start. Add only whole windows within one RAM tuple
// before removing every window touched by a fixed reservation or MEMRSV.
typedef struct {
  BOOLEAN  Allowed[(RPC_LIMIT - RPC_BYTES) / RPC_ALIGN + 1];
} RPC_WINDOWS;

STATIC VOID
MarkWindows (IN OUT RPC_WINDOWS *Windows, IN UINT64 Start, IN UINT64 End, IN BOOLEAN Ram)
{
  UINTN  I;

  if (Start >= RPC_LIMIT) {
    return;
  }

  End = MIN (End, RPC_LIMIT);
  if (Ram) {
    I = (Start + RPC_ALIGN - 1) / RPC_ALIGN;
    for (; I * RPC_ALIGN + RPC_BYTES <= End; ++I) {
      Windows->Allowed[I] = TRUE;
    }
  } else {
    I = (Start < RPC_BYTES) ? 0 : (Start - RPC_BYTES) / RPC_ALIGN + 1;
    for (; (I < ARRAY_SIZE (Windows->Allowed)) && (I * RPC_ALIGN < End); ++I) {
      Windows->Allowed[I] = FALSE;
    }
  }
}

STATIC VOID
FindWindow (IN CONST MAP *Map, IN CONST RPC_WINDOWS *Windows, IN OUT RPC_REQUEST *Rpc)
{
  RELAY_CHECK  Check = { 0 };
  UINTN        I;
  UINT64       Start;

  for (I = 0; I < ARRAY_SIZE (Windows->Allowed); ++I) {
    if (!Windows->Allowed[I]) {
      continue;
    }

    Start = I * RPC_ALIGN;
    if (CheckPages (Map, Start, Start + RPC_BYTES, EfiConventionalMemory, &Check)) {
      Rpc->Candidate = Start;
      Rpc->Found = TRUE;
      return;
    }

    // Every later start through this bad page would fail on the same page.
    I = Check.MapPage / RPC_ALIGN;
  }
}

STATIC VOID
ObserveReserved (IN OUT TREE *Tree, IN UINT64 Start, IN UINT64 End,
                 IN COVERAGE Match)
{
  UINTN     I;
  COVERAGE  Result;

  for (I = 0; I < ARRAY_SIZE (mTargets); ++I) {
    if ((Start < mTargets[I].End) && (mTargets[I].Start < End)) {
      Result = ((Start <= mTargets[I].Start) && (End >= mTargets[I].End)) ? Match : Partial;
      if ((Result > Tree->Cover[I]) && (Match > NoMatch)) {
        Tree->Cover[I] = Result;
      }
    }
  }
}

STATIC BOOLEAN
RangeLine (IN OUT UINTN *Lines, IN CONST CHAR16 *Label)
{
  if (!gDiagQuiet && (*Lines != 0) && (*Lines % PAGE_RANGES == 0)) {
    DiagPrint (L"Press any key for more ranges.\r\n");
    if (!NextPage ()) {
      return FALSE;
    }

    DiagConsolePage ();
    DiagPrint (L"%s ranges [start,end):\r\n", Label);
  }

  ++*Lines;
  return TRUE;
}

STATIC BOOLEAN
ShowRequest (IN OUT UINTN *Lines, IN CONST CHAR16 *Label, IN CONST TREE *Tree,
             IN CONST CHAR8 *Kind, IN CONST CHAR8 *Name, IN UINT64 Size)
{
  CONST RPC_REQUEST  *Rpc = &Tree->Rpc;

  if (!RangeLine (Lines, Label)) {
    return FALSE;
  }

  DiagPrint (L"DYNAMIC %a size=%lx %.32a\r\n", Kind, Size, Name);
  if ((Tree->Dynamic != 1) || !Rpc->Parsed) {
    return TRUE;
  }

  if (!RangeLine (Lines, Label)) {
    return FALSE;
  }

  DiagPrint (L"align=%lx alloc-base=%lx span=%lx\r\n", Rpc->Alignment, Rpc->Base, Rpc->Span);
  if (Rpc->Found) {
    if (!RangeLine (Lines, Label)) {
      return FALSE;
    }

    DiagPrint (L"EFI candidate [%lx,%lx) only, not allocated\r\n",
               Rpc->Candidate, Rpc->Candidate + RPC_BYTES);
  }

  return TRUE;
}

STATIC BOOLEAN
ShowRange (IN OUT UINTN *Lines, IN CONST CHAR16 *Label, IN CONST CHAR8 *Kind, IN CONST CHAR8 *Name,
           IN UINT64 Start, IN UINT64 End, IN CONST RELAY_CHECK *Check)
{
  if (!RangeLine (Lines, Label)) {
    return FALSE;
  }

  if (Check->MapError != NULL) {
    DiagPrint (L"%a %016lx..%016lx %.22a %s@%lx t=%u\r\n",
               Kind, Start, End, Name, Check->MapError, Check->MapPage, Check->MapType);
  } else {
    DiagPrint (L"%a %016lx..%016lx %.32a %s\r\n", Kind, Start, End, Name,
               (Check->MapType == EfiMaxMemoryType) ? L"" : L"OK");
  }
  return TRUE;
}

STATIC BOOLEAN
AuditRange (IN CONST MAP *Map, IN OUT TREE *Tree, IN OUT UINTN *Lines,
            IN CONST CHAR16 *Label, IN CONST CHAR8 *Kind, IN CONST CHAR8 *Name,
            IN UINT64 Start, IN UINT64 End, IN EFI_MEMORY_TYPE Expected)
{
  RELAY_CHECK  Check = { 0 };

  if (Expected == EfiMaxMemoryType) {
    Check.MapType = EfiMaxMemoryType; // RAM bank, no fixed EFI type.
  } else if (!CheckPages (Map, Start, End, Expected, &Check) && (Label == NULL)) {
    ++Tree->Errors;
  }

  return (Label == NULL) || ShowRange (Lines, Label, Kind, Name, Start, End, &Check);
}

STATIC BOOLEAN
ScanTree (IN CONST MAP *Map, IN OUT TREE *Tree, IN CONST CHAR16 *Label)
{
  CONST VOID   *Fdt;
  CONST UINT8  *Reg;
  CONST CHAR8  *Kind;
  INT32        AddressCells, SizeCells, TupleBytes, Parent, Node, Length, Pass, Count, I;
  UINT64       Start, Size;
  BOOLEAN      Reserved, Reuse, Cma, Unmapped;
  EFI_MEMORY_TYPE Expected;
  COVERAGE     Match;
  UINTN        Lines;
  RPC_WINDOWS  Windows = { 0 };

  Fdt = Tree->Data;
  Lines = 0;
  AddressCells = FdtAddressCells (Fdt, 0);
  SizeCells = FdtSizeCells (Fdt, 0);
  if ((AddressCells < 1) || (AddressCells > 2) || (SizeCells < 1) || (SizeCells > 2)) {
    return FALSE;
  }

  TupleBytes = (AddressCells + SizeCells) * 4;
  for (Pass = 0; Pass < 2; ++Pass) {
    Reserved = (Pass == 1);
    Parent = Reserved ? FdtPathOffset (Fdt, "/reserved-memory") : 0;
    if (Parent == -FDT_ERR_NOTFOUND) {
      break;
    }

    if ((Parent < 0) || (Reserved &&
        (!Enabled (Fdt, Parent) || (FdtGetProp (Fdt, Parent, "#address-cells", NULL) == NULL) ||
         (FdtGetProp (Fdt, Parent, "#size-cells", NULL) == NULL) ||
         (FdtAddressCells (Fdt, Parent) != AddressCells) || (FdtSizeCells (Fdt, Parent) != SizeCells) ||
         !PropertyEquals (Fdt, Parent, "ranges", "", 0)))) {
      return FALSE;
    }

    for (Node = FdtFirstSubnode (Fdt, Parent); Node >= 0; Node = FdtNextSubnode (Fdt, Node)) {
      if (!Enabled (Fdt, Node) || (!Reserved && !PropertyEquals (Fdt, Node, "device_type", "memory", 7))) {
        continue;
      }

      Reuse = Cma = FALSE;
      Match = NoMatch;
      Kind = "RAM";
      Expected = EfiMaxMemoryType;
      if (Reserved) {
        Reuse = FdtGetProp (Fdt, Node, "reusable", NULL) != NULL;
        Cma = FdtGetProp (Fdt, Node, "linux,cma-default", NULL) != NULL;
        Unmapped = FdtGetProp (Fdt, Node, "no-map", NULL) != NULL;
        if ((Unmapped && (Reuse || Cma)) ||
            (Reuse && !PropertyEquals (Fdt, Node, "reusable", "", 0)) ||
            (Cma && !PropertyEquals (Fdt, Node, "linux,cma-default", "", 0)) ||
            (Unmapped && !PropertyEquals (Fdt, Node, "no-map", "", 0))) {
          return FALSE;
        }

        Kind = Cma ? (Reuse ? "CMA+REUSE" : "CMA") : Reuse ? "REUSE" : Unmapped ? "NOMAP" : "RESV";
        Expected = Unmapped ? EfiReservedMemoryType : EfiBootServicesData;
        if (!Reuse && !Cma) {
          Match = Unmapped ? NoMap : Static;
        }
      }

      Reg = FdtGetProp (Fdt, Node, "reg", &Length);
      if ((Reg == NULL) && Reserved && (Length == -FDT_ERR_NOTFOUND)) {
        Reg = FdtGetProp (Fdt, Node, "size", &Length);
        if ((Reg == NULL) || (Length != SizeCells * 4)) {
          return FALSE;
        }

        Size = ReadCells (Reg, SizeCells);
        if (Size == 0) {
          return FALSE;
        }

        if (Label == NULL) {
          ++Tree->Dynamic;
          ReadRpc (Fdt, Node, Size, Reuse, Cma, &Tree->Rpc);
        } else if (!ShowRequest (&Lines, Label, Tree, Kind, FdtGetName (Fdt, Node, NULL), Size)) {
          return FALSE;
        }

        continue;
      }

      if ((Reg == NULL) || (Length <= 0) || (Length % TupleBytes != 0)) {
        return FALSE;
      }

      for (; Length >= TupleBytes; Length -= TupleBytes, Reg += TupleBytes) {
        Start = ReadCells (Reg, AddressCells);
        Size = ReadCells (Reg + AddressCells * 4, SizeCells);
        if ((Size == 0) || (Size > MAX_UINT64 - Start)) {
          return FALSE;
        }

        if (Label == NULL) {
          MarkWindows (&Windows, Start, Start + Size, !Reserved);
          if (Reserved) {
            ++Tree->Fixed;
            ObserveReserved (Tree, Start, Start + Size, Match);
          } else {
            ++Tree->Banks;
          }
        }

        if (!AuditRange (Map, Tree, &Lines, Label, Kind, FdtGetName (Fdt, Node, NULL),
                         Start, Start + Size, Expected)) {
          return FALSE;
        }
      }
    }

    if (Node != -FDT_ERR_NOTFOUND) {
      return FALSE;
    }
  }

  // The pinned Linux stub deletes these entries. List them, but do not count them as coverage.
  Count = FdtGetNumberOfReserveMapEntries (Fdt);
  if (Count < 0) {
    return FALSE;
  }

  for (I = 0; I < Count; ++I) {
    if ((FdtGetReserveMapEntry (Fdt, I, &Start, &Size) != 0) || (Size > MAX_UINT64 - Start)) {
      return FALSE;
    }

    // The historical stub removes MEMRSV. Require independent persistent
    // protection in the EFI map. Boot Services data alone would be reclaimed.
    if (Label == NULL) {
      ++Tree->MemRsv;
      MarkWindows (&Windows, Start, Start + Size, FALSE);
    }

    if ((Size == 0) || !AuditRange (Map, Tree, &Lines, Label, "MEMRSV", "(stub removes)",
                                   Start, Start + Size, EfiReservedMemoryType)) {
      return FALSE;
    }
  }

  if ((Label == NULL) && (Tree->Dynamic == 1) && Tree->Rpc.Matches) {
    FindWindow (Map, &Windows, &Tree->Rpc);
  }

  return TRUE;
}

STATIC VOID
Summary (IN CONST CHAR16 *Label, IN CONST TREE *Tree)
{
  STATIC CONST CHAR16  *CONST Names[] = { L"none", L"partial", L"static", L"no-map" };

  if (!Tree->ValidRanges) {
    DiagPrint (L"%s ranges: unavailable/invalid\r\n", Label);
    return;
  }

  DiagPrint (L"%s RAM tuples=%u IPC SHM=%s BOOT INFO=%s\r\n", Label, (UINT32)Tree->Banks,
             Names[Tree->Cover[0]], Names[Tree->Cover[1]]);
  DiagPrint (L"%s fixed=%u dynamic=%u MEMRSV=%u map errors=%u fastrpc=%s\r\n",
             Label, Tree->Fixed, Tree->Dynamic, Tree->MemRsv, Tree->Errors,
             (Tree->Dynamic != 1) ? L"COUNT" : !Tree->Rpc.Matches ? L"CONSTRAINTS" :
             Tree->Rpc.Found ? L"FIT" : L"NO-FIT");
}

// Match the Linux reader's DT layout before using the pinned Umi ramoops lib.
STATIC CONST CHAR16 *
RelayTreeError (CONST TREE *Abl)
{
  CONST VOID  *Fdt = Abl->Data;
  CONST CHAR16 *BoardError;
  INT32       Parent, Node, Length;
  CONST UINT8 *Reg;
  UINTN       I;
  STATIC CONST struct {
    CONST CHAR8 *Name;
    UINT64      Expected;
    CONST CHAR16 *Error;
  } Sizes[] = {
    { "record-size",  UMI_RAMOOPS_RECORD_BYTES,  L"T9-record" },
    { "console-size", UMI_RAMOOPS_CONSOLE_BYTES, L"TA-console" },
    { "pmsg-size",    UMI_RAMOOPS_PMSG_BYTES,    L"TB-pmsg" },
    { "ecc-size",     UMI_RAMOOPS_ECC_BYTES,     L"TC-ecc" }
  };

  if (!Abl->ValidRanges) {
    return L"T1-ABL-ranges";
  }
  BoardError = RelayBoardError (Fdt);
  if (BoardError != NULL) {
    return BoardError;
  }
  Parent = FdtPathOffset (Fdt, "/reserved-memory");
  Node = FdtPathOffset (Fdt, UMI_RAMOOPS_PATH);
  if (Parent < 0) {
    return L"T3-parent";
  }
  if (Node < 0) {
    return L"T4-node";
  }
  if (!Enabled (Fdt, Node)) {
    return L"T5-status";
  }
  if ((FdtAddressCells (Fdt, Parent) != 2) || (FdtSizeCells (Fdt, Parent) != 2)) {
    return L"T6-cells";
  }
  if (!PropertyEquals (Fdt, Node, "compatible", "ramoops", sizeof ("ramoops"))) {
    return L"T7-compatible";
  }
  if (!PropertyEquals (Fdt, Node, "no-map", "", 0)) {
    return L"T8-no-map";
  }
  for (I = 0; I < ARRAY_SIZE (Sizes); ++I) {
    CONST UINT8 *Value = FdtGetProp (Fdt, Node, Sizes[I].Name, &Length);
    if ((Value == NULL) || (Length != 4) || (ReadCells (Value, 1) != Sizes[I].Expected)) {
      return Sizes[I].Error;
    }
  }
  Reg = FdtGetProp (Fdt, Node, "reg", &Length);
  if ((Reg == NULL) || (Length != 16) || (ReadCells (Reg, 2) != UMI_RAMOOPS_BASE) ||
      (ReadCells (Reg + 8, 2) != UMI_RAMOOPS_BYTES)) {
    return L"TD-reg";
  }
  return NULL;
}

STATIC BOOLEAN
ListRanges (IN CONST MAP *Map, TREE *Abl, TREE *Efi, BOOLEAN SameBytes)
{
  if (Abl->ValidRanges) {
    DiagPrint (L"ABL ranges [start,end):\r\n");
    if (!ScanTree (Map, Abl, L"ABL")) {
      return FALSE;
    }
  }

  if (Efi->ValidRanges) {
    if (SameBytes && Abl->ValidRanges) {
      DiagPrint (L"EFI ranges: identical to ABL.\r\n");
    } else {
      if (!gDiagQuiet && Abl->ValidRanges) {
        DiagPrint (L"Press any key for EFI ranges.\r\n");
        if (!NextPage ()) {
          return FALSE;
        }

        DiagConsolePage ();
      }

      DiagPrint (L"EFI ranges [start,end):\r\n");
      if (!ScanTree (Map, Efi, L"EFI")) {
        return FALSE;
      }
    }
  }

  return TRUE;
}

STATIC EFI_STATUS
RunAudit (IN EFI_SYSTEM_TABLE *SystemTable, IN BOOLEAN ForBoot)
{
  MAP                Map = { 0 };
  RELAY_CHECK        Ipc = { 0 }, Boot = { 0 };
  TREE               Abl = { 0 }, Efi = { 0 };
  EFI_INPUT_KEY      Key;
  EFI_HOB_GUID_TYPE  *Hob;
  VOID               *HobList;
  UINT64             AblAddress = 0, EfiAddress = 0;
  UINTN              I, Matches = 0;
  BOOLEAN            SameBytes, IpcReserved, BootReserved, Passed, RelayReady;
  CONST CHAR16       *AblState, *EfiState;

  DiagConsoleStart ();
  DiagPrint (ForBoot ? L"UMI_EFI_RAM2 - pre-start FDT audit\r\n" :
                       L"UMI_FDT_AUDIT v4 - read only, no Linux launch\r\n");
  if (!ReadMap (&Map)) {
    DiagPrint (L"Cannot bound FDT reads: EFI memory map unavailable.\r\n");
    if (Map.Map != NULL) {
      gBS->FreePool (Map.Map);
    }

    if (!ForBoot) {
      NextPage ();
    }
    DiagConsoleStop ();
    return EFI_DEVICE_ERROR;
  }

  AblState = L"no entry-argument HOB";
  if (!EFI_ERROR (EfiGetSystemConfigurationTable (&gEfiHobListGuid, &HobList)) && (HobList != NULL)) {
    Hob = GetFirstGuidHob (&gSiliciumEntryArgHobGuid);
    if ((Hob != NULL) && (GET_GUID_HOB_DATA_SIZE (Hob) >= sizeof (AblAddress))) {
      AblAddress = ReadUnaligned64 (GET_GUID_HOB_DATA (Hob));
      AblState = Inspect (&Map, AblAddress, TRUE, &Abl);
    }
  }

  for (I = 0; I < SystemTable->NumberOfTableEntries; ++I) {
    if (CompareGuid (&SystemTable->ConfigurationTable[I].VendorGuid, &gFdtTableGuid)) {
      if (Matches++ == 0) {
        EfiAddress = (UINTN)SystemTable->ConfigurationTable[I].VendorTable;
      }
    }
  }

  EfiState = (Matches == 0) ? L"not published" : Inspect (&Map, EfiAddress, FALSE, &Efi);
  DiagPrint (L"ABL x0/HOB %016lx: %s\r\n", AblAddress, AblState);
  DiagPrint (L"EFI FDT GUID entries=%u (first)\r\n", (UINT32)Matches);
  DiagPrint (L"EFI table  %016lx: %s\r\n", EfiAddress, EfiState);
  if (Abl.Data != NULL) {
    DiagPrint (L"ABL bytes=%u crc32=%08x\r\n", Abl.Size, Abl.Crc);
    Abl.ValidRanges = ScanTree (&Map, &Abl, NULL);
  }

  if (Efi.Data != NULL) {
    DiagPrint (L"EFI bytes=%u crc32=%08x\r\n", Efi.Size, Efi.Crc);
    Efi.ValidRanges = ScanTree (&Map, &Efi, NULL);
  }

  SameBytes = FALSE;
  if ((Abl.Data != NULL) && (Efi.Data != NULL)) {
    SameBytes = (Abl.Size == Efi.Size) && (CompareMem (Abl.Data, Efi.Data, Abl.Size) == 0);
    DiagPrint (L"Comparison: %s\r\n", (Abl.Data == Efi.Data) ? L"same pointer" :
           SameBytes ? L"distinct pointers, equal bytes" : L"distinct bytes");
  } else {
    DiagPrint (L"Comparison: unavailable\r\n");
  }

  Summary (L"ABL", &Abl);
  Summary (L"EFI", &Efi);
  IpcReserved = CheckPages (&Map, mTargets[0].Start, mTargets[0].End, EfiReservedMemoryType, &Ipc);
  BootReserved = CheckPages (&Map, mTargets[1].Start, mTargets[1].End, EfiReservedMemoryType, &Boot);
  Passed = (Matches == 1) && SameBytes && (Abl.Data != Efi.Data) && Abl.ValidRanges && Efi.ValidRanges &&
           (Abl.Errors == 0) && (Efi.Errors == 0) &&
           Abl.Rpc.Found && Efi.Rpc.Found &&
           (Abl.Banks > 0) && (Efi.Cover[0] == NoMap) && (Efi.Cover[1] == NoMap) && IpcReserved && BootReserved;
  if (ForBoot) {
    // The first handoff targets only the measured CSOT layout. Require
    // the same ramoops protections even though this app never writes it.
    Passed = Passed && (Abl.Banks == 3) && (Abl.Fixed == 21) && (Abl.MemRsv == 0) &&
             (RelayTreeError (&Abl) == NULL) &&
             CheckPages (&Map, UMI_RAMOOPS_BASE, UMI_RAMOOPS_BASE + UMI_RAMOOPS_BYTES, EfiReservedMemoryType, &Boot);
  }

  DiagPrint (L"EFI reserved pages: IPC SHM=%s BOOT INFO=%s\r\n",
             IpcReserved ? L"yes" : L"no", BootReserved ? L"yes" : L"no");
  DiagPrint (L"Umi FDT handoff audit: %s\r\n", Passed ? L"PASS" : L"INCOMPLETE");
  if (ForBoot) {
    DiagConsoleStop ();
    gBS->FreePool (Map.Map);
    return Passed ? EFI_SUCCESS : EFI_UNSUPPORTED;
  }

  if (Matches > 1) {
    DiagPrint (L"Duplicate EFI entries: comparison is only for the first.\r\n");
  }

  if (gDiagSeal != NULL) {
    BOOLEAN Complete;
    RELAY_CHECK Check = { 0 };
    // Use the pinned board library only for its known, fully reserved console.
    Check.TreeError = RelayTreeError (&Abl);
    CheckPages (&Map, UMI_RAMOOPS_BASE, UMI_RAMOOPS_BASE + UMI_RAMOOPS_BYTES, EfiReservedMemoryType, &Check);
    gDiagQuiet = TRUE;
    Complete = ListRanges (&Map, &Abl, &Efi, SameBytes);
    gDiagQuiet = FALSE;
    RelayReady = gDiagSeal (&Check, Complete);
  } else {
    RelayReady = FALSE;
  }
  DiagPrint (L"Press any key for ranges.\r\n");
  if (NextPage ()) {
    DiagConsolePage ();
    if (ListRanges (&Map, &Abl, &Efi, SameBytes)) {
      if (RelayReady) {
        DiagPrint (L"End of read-only audit. Hold Volume Down to warm-reset to ABL Fastboot.\r\n");
        if (NextPageKey (&Key) && (Key.ScanCode == SCAN_DOWN)) {
          DiagPrint (L"Requesting EFI_RESET_WARM; keep Volume Down held until Fastboot appears.\r\n");
          gST->RuntimeServices->ResetSystem (EfiResetWarm, EFI_SUCCESS, 0, NULL);
          DiagPrint (L"EFI_RESET_WARM returned; check the Umi reset diagnostics. Press any key to return.\r\n");
          NextPage ();
        } else {
          DiagPrint (L"Warm reset not requested. Press any key to return.\r\n");
          NextPage ();
        }
      } else {
        DiagPrint (L"End of read-only audit. Press any key to return.\r\n");
        NextPage ();
      }
    }
  }

  DiagConsoleStop ();
  gBS->FreePool (Map.Map);
  return EFI_SUCCESS;
}

EFI_STATUS
AuditLinuxHandoff (VOID)
{
  return RunAudit (gST, TRUE);
}

EFI_STATUS
EFIAPI
UefiMain (IN EFI_HANDLE ImageHandle, IN EFI_SYSTEM_TABLE *SystemTable)
{
  (VOID)ImageHandle;
  return RunAudit (SystemTable, FALSE);
}
