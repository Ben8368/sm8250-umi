// SPDX-License-Identifier: GPL-2.0-only
#include <Uefi.h>
#include <Library/BaseMemoryLib.h>
#include <Library/DevicePathLib.h>
#include <Protocol/DevicePath.h>
#define FNOS_ESP 1
#define FNOS_ESP_SIGNATURE { 0x78, 0x56, 0x34, 0x12, 0x34, 0x12, 0x78, 0x56, \
                             0x9a, 0xbc, 0x12, 0x34, 0x56, 0x78, 0x9a, 0xbc }
#include "PhysicalEsp.h"
#include "UmiUfsProbe.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

INTN EFIAPI CompareMem(CONST VOID *left, CONST VOID *right, UINTN length) {
  return memcmp(left, right, length);
}

VOID *EFIAPI CopyMem(VOID *to, CONST VOID *from, UINTN length) {
  return memcpy(to, from, length);
}

VOID *EFIAPI ZeroMem(VOID *buffer, UINTN length) {
  return memset(buffer, 0, length);
}

UINT8 EFIAPI DevicePathType(CONST VOID *node) {
  return ((CONST EFI_DEVICE_PATH_PROTOCOL *)node)->Type & 0x7f;
}

UINT8 EFIAPI DevicePathSubType(CONST VOID *node) {
  return ((CONST EFI_DEVICE_PATH_PROTOCOL *)node)->SubType;
}

UINTN EFIAPI DevicePathNodeLength(CONST VOID *node) {
  CONST EFI_DEVICE_PATH_PROTOCOL *header = node;
  return header->Length[0] | ((UINTN)header->Length[1] << 8);
}

EFI_DEVICE_PATH_PROTOCOL *EFIAPI NextDevicePathNode(CONST VOID *node) {
  return (EFI_DEVICE_PATH_PROTOCOL *)((CONST UINT8 *)node + DevicePathNodeLength(node));
}

BOOLEAN EFIAPI IsDevicePathEnd(CONST VOID *node) {
  return DevicePathType(node) == END_DEVICE_PATH_TYPE &&
         DevicePathSubType(node) == END_ENTIRE_DEVICE_PATH_SUBTYPE;
}

EFI_DEVICE_PATH_PROTOCOL *EFIAPI DevicePathFromHandle(EFI_HANDLE handle) {
  (void)handle;
  return NULL;
}

static UINT8 storage[sizeof(UFS_DEVICE_PATH) + sizeof(HARDDRIVE_DEVICE_PATH) +
                     2 * sizeof(EFI_DEVICE_PATH_PROTOCOL)];

static VOID set_node(EFI_DEVICE_PATH_PROTOCOL *node, UINT8 type, UINT8 subtype, UINTN size) {
  node->Type = type;
  node->SubType = subtype;
  node->Length[0] = (UINT8)size;
  node->Length[1] = (UINT8)(size >> 8);
}

static EFI_DEVICE_PATH_PROTOCOL *valid_path(VOID) {
  UFS_DEVICE_PATH *ufs = (UFS_DEVICE_PATH *)storage;
  HARDDRIVE_DEVICE_PATH *partition = (HARDDRIVE_DEVICE_PATH *)(storage + sizeof(*ufs));
  EFI_DEVICE_PATH_PROTOCOL *end = (EFI_DEVICE_PATH_PROTOCOL *)((UINT8 *)partition + sizeof(*partition));
  static CONST UINT8 signature[16] = FNOS_ESP_SIGNATURE;

  ZeroMem(storage, sizeof(storage));
  set_node(&ufs->Header, MESSAGING_DEVICE_PATH, MSG_UFS_DP, sizeof(*ufs));
  set_node(&partition->Header, MEDIA_DEVICE_PATH, MEDIA_HARDDRIVE_DP, sizeof(*partition));
  partition->MBRType = MBR_TYPE_EFI_PARTITION_TABLE_HEADER;
  partition->SignatureType = SIGNATURE_TYPE_GUID;
  CopyMem(partition->Signature, signature, sizeof(signature));
  set_node(end, END_DEVICE_PATH_TYPE, END_ENTIRE_DEVICE_PATH_SUBTYPE, sizeof(*end));
  return (EFI_DEVICE_PATH_PROTOCOL *)storage;
}

int main(void) {
  EFI_DEVICE_PATH_PROTOCOL *path = valid_path();
  HARDDRIVE_DEVICE_PATH *partition = (HARDDRIVE_DEVICE_PATH *)(storage + sizeof(UFS_DEVICE_PATH));
  EFI_PARTITION_TABLE_HEADER header = { 0 };

  assert(!IsUfsDiskPath(path));
  assert(CheckPhysicalEspPath(path) == EFI_SUCCESS);
  partition->Signature[0] ^= 1;
  assert(CheckPhysicalEspPath(path) == EFI_UNSUPPORTED);
  partition->Signature[0] ^= 1;
  path->SubType = 0;
  assert(CheckPhysicalEspPath(path) == EFI_UNSUPPORTED);
  path = valid_path();
  set_node((EFI_DEVICE_PATH_PROTOCOL *)partition, END_DEVICE_PATH_TYPE, END_ENTIRE_DEVICE_PATH_SUBTYPE,
           sizeof(EFI_DEVICE_PATH_PROTOCOL));
  assert(IsUfsDiskPath(path));
  partition->Header.Length[0] = 0;
  assert(!IsUfsDiskPath(path));
  set_node(&partition->Header, MEDIA_DEVICE_PATH, MEDIA_FILEPATH_DP, sizeof(partition->Header));
  assert(!IsUfsDiskPath(path));
  assert(!IsPrimaryGptHeader(&header, 512, 1023));
  header.Header.Signature = EFI_PTAB_HEADER_ID;
  header.Header.HeaderSize = sizeof(header);
  header.MyLBA = 1;
  header.AlternateLBA = 1023;
  header.FirstUsableLBA = 34;
  header.LastUsableLBA = 990;
  assert(!IsPrimaryGptHeader(&header, 512, 1023));
  header.Header.Revision = 0x10000;
  header.PartitionEntryLBA = 2;
  header.NumberOfPartitionEntries = 128;
  header.SizeOfPartitionEntry = 128;
  assert(IsPrimaryGptHeader(&header, 512, 1023));
  assert(!IsPrimaryGptHeader(&header, 512, 1024));
  header.PartitionEntryLBA = 3;
  assert(!IsPrimaryGptHeader(&header, 512, 1023));
  header.PartitionEntryLBA = 2;
  header.NumberOfPartitionEntries = 0xffffffffU;
  assert(!IsPrimaryGptHeader(&header, 4096, 1023));
  header.NumberOfPartitionEntries = 128;
  header.SizeOfPartitionEntry = 144;
  assert(!IsPrimaryGptHeader(&header, 4096, 1023));
  header.SizeOfPartitionEntry = 128;
  header.FirstUsableLBA = 6;
  header.LastUsableLBA = 1018;
  assert(IsPrimaryGptHeader(&header, 4096, 1023));
  header.LastUsableLBA++;
  assert(!IsPrimaryGptHeader(&header, 4096, 1023));
  header.FirstUsableLBA = 34;
  header.LastUsableLBA = 990;
  assert(!IsPrimaryGptHeader(&header, 512, 1000));
  header.Header.HeaderSize = 513;
  assert(!IsPrimaryGptHeader(&header, 512, 1023));
  path = valid_path();
  ((EFI_DEVICE_PATH_PROTOCOL *)storage)->Length[0] = 0;
  assert(CheckPhysicalEspPath(path) == EFI_UNSUPPORTED);
  puts("UFS and GPT partition selector cases passed");
  return 0;
}
