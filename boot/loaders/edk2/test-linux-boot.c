// SPDX-License-Identifier: GPL-2.0-only
// Production launcher fault injection using the pinned UEFI interfaces.
#include <Uefi.h>
#include <Guid/LinuxEfiInitrdMedia.h>
#include <Guid/Fdt.h>
#include <Library/BaseMemoryLib.h>
#include <Library/DevicePathLib.h>
#include <Library/FdtLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>
#include <Protocol/BlockIo.h>
#include <Protocol/LoadedImage.h>
#include <Protocol/LoadFile2.h>
#include <Protocol/SimpleFileSystem.h>
#undef FdtTotalSize
UINT32 EFIAPI FdtTotalSize(CONST VOID *tree);
UINT32 EFIAPI ReadUnaligned32(CONST VOID *pointer);
UINT64 EFIAPI ReadUnaligned64(CONST VOID *pointer);
#include "LinuxBoot.c"
#include "LinuxTree.c"
#include <assert.h>
#include <libfdt.h>
#include <setjmp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

EFI_GUID gFdtTableGuid, gEfiDevicePathProtocolGuid, gEfiLoadFile2ProtocolGuid;
EFI_GUID gEfiSimpleFileSystemProtocolGuid, gEfiLoadedImageProtocolGuid;
EFI_BOOT_SERVICES *gBS;

static const char *scenario;
static unsigned char original[4096];
static void *current_tree, *tree_copy;
static EFI_HANDLE child = (EFI_HANDLE)(UINTN)0x1234;
static EFI_HANDLE provider = (EFI_HANDLE)(UINTN)0x5678;
static EFI_HANDLE *live_handles;
static EFI_LOADED_IMAGE_PROTOCOL image, replacement;
static BOOLEAN child_live, provider_live, copy_freed;
static unsigned unloads, starts, quiesces;
static jmp_buf stopped;

static int mode(const char *name) { return strcmp(scenario, name) == 0; }

UINTN EFIAPI Print(CONST CHAR16 *format, ...) { return 0; }
VOID *EFIAPI CopyMem(VOID *to, CONST VOID *from, UINTN bytes) { return memcpy(to, from, bytes); }
VOID *EFIAPI AllocatePages(UINTN pages) { return malloc(EFI_PAGES_TO_SIZE(pages)); }
VOID EFIAPI FreePages(VOID *buffer, UINTN pages) { free(buffer); }
VOID *EFIAPI AllocateCopyPool(UINTN bytes, CONST VOID *source) {
  tree_copy = malloc(bytes);
  assert(tree_copy != NULL);
  copy_freed = FALSE;
  return memcpy(tree_copy, source, bytes);
}
VOID EFIAPI FreePool(VOID *buffer) {
  if (buffer == tree_copy) {
    assert(current_tree != buffer);
    copy_freed = TRUE;
  }
  if (buffer == live_handles) live_handles = NULL;
  free(buffer);
}
UINT32 EFIAPI Fdt32ToCpu(UINT32 n) { return fdt32_to_cpu(n); }
UINT64 EFIAPI Fdt64ToCpu(UINT64 n) { return fdt64_to_cpu(n); }
UINT32 EFIAPI FdtTotalSize(CONST VOID *tree) { return fdt_totalsize(tree); }
UINT32 EFIAPI ReadUnaligned32(CONST VOID *pointer) { UINT32 value; memcpy(&value, pointer, sizeof(value)); return value; }
UINT64 EFIAPI ReadUnaligned64(CONST VOID *pointer) { UINT64 value; memcpy(&value, pointer, sizeof(value)); return value; }
INT32 EFIAPI FdtCheckHeader(CONST VOID *tree) { return fdt_check_header(tree); }
INT32 EFIAPI FdtPathOffset(CONST VOID *tree, CONST CHAR8 *path) { return fdt_path_offset(tree, path); }
CONST VOID *EFIAPI FdtGetProp(CONST VOID *tree, INT32 node, CONST CHAR8 *name, INT32 *length) {
  return fdt_getprop(tree, node, name, length);
}
INT32 EFIAPI FdtDelProp(VOID *tree, INT32 node, CONST CHAR8 *name) {
  return fdt_delprop(tree, node, name);
}
EFI_STATUS EFIAPI EfiGetSystemConfigurationTable(EFI_GUID *guid, VOID **table) {
  *table = current_tree;
  return EFI_SUCCESS;
}
BOOLEAN EFIAPI IsDevicePathEnd(CONST VOID *path) {
  const EFI_DEVICE_PATH_PROTOCOL *node = path;
  return node->Type == END_DEVICE_PATH_TYPE && node->SubType == END_ENTIRE_DEVICE_PATH_SUBTYPE;
}
UINTN EFIAPI DevicePathNodeLength(CONST VOID *path) {
  const EFI_DEVICE_PATH_PROTOCOL *node = path;
  return node->Length[0] | (node->Length[1] << 8);
}
EFI_DEVICE_PATH_PROTOCOL *EFIAPI FileDevicePath(EFI_HANDLE device, CONST CHAR16 *name) {
  return calloc(1, sizeof(EFI_DEVICE_PATH_PROTOCOL));
}

static EFI_STATUS EFIAPI close_file(EFI_FILE_PROTOCOL *file) { return EFI_SUCCESS; }
static EFI_STATUS EFIAPI read_file(EFI_FILE_PROTOCOL *file, UINTN *bytes, VOID *buffer) {
  if (*bytes == 1) *bytes = 0;
  return EFI_SUCCESS;
}
static EFI_FILE_PROTOCOL payload = { .Read = read_file, .Close = close_file };
static EFI_STATUS EFIAPI open_file(EFI_FILE_PROTOCOL *root, EFI_FILE_PROTOCOL **file,
                                  CHAR16 *name, UINT64 flags, UINT64 attributes) {
  *file = &payload;
  return EFI_SUCCESS;
}
static EFI_FILE_PROTOCOL root = { .Open = open_file, .Close = close_file };
static EFI_STATUS EFIAPI open_volume(EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *fs, EFI_FILE_PROTOCOL **out) {
  *out = &root;
  return EFI_SUCCESS;
}
static EFI_SIMPLE_FILE_SYSTEM_PROTOCOL fs = { .OpenVolume = open_volume };

static EFI_STATUS EFIAPI handle_protocol(EFI_HANDLE handle, EFI_GUID *guid, VOID **out) {
  if (guid == &gEfiSimpleFileSystemProtocolGuid) {
    *out = &fs;
  } else {
    assert(guid == &gEfiLoadedImageProtocolGuid && handle == child && child_live);
    if (starts && mode("identity-failure")) return EFI_DEVICE_ERROR;
    if (starts && mode("reused-handle")) {
      replacement = image;
      replacement.ImageBase = (VOID *)(UINTN)0x87650000;
    }
    *out = starts && mode("reused-handle") ? &replacement : &image;
  }
  return EFI_SUCCESS;
}
static EFI_STATUS EFIAPI crc32(VOID *data, UINTN bytes, UINT32 *crc) {
  *crc = bytes == INITRD_BYTES ? INITRD_CRC : KERNEL_CRC;
  return EFI_SUCCESS;
}
static EFI_STATUS EFIAPI load_image(BOOLEAN policy, EFI_HANDLE parent,
                                   EFI_DEVICE_PATH_PROTOCOL *path, VOID *data,
                                   UINTN bytes, EFI_HANDLE *out) {
  assert(bytes == KERNEL_BYTES);
  child_live = TRUE;
  *out = child;
  image.ImageBase = (VOID *)(UINTN)0x12340000;
  image.ImageSize = KERNEL_BYTES;
  return EFI_SUCCESS;
}
static EFI_STATUS EFIAPI locate_path(EFI_GUID *guid, EFI_DEVICE_PATH_PROTOCOL **path, EFI_HANDLE *out) {
  return EFI_NOT_FOUND;
}
static EFI_STATUS EFIAPI install_provider(EFI_HANDLE *out, ...) {
  provider_live = TRUE;
  *out = provider;
  return EFI_SUCCESS;
}
static EFI_STATUS EFIAPI remove_provider(EFI_HANDLE handle, ...) {
  assert(handle == provider && provider_live && current_tree == original);
  if (mode("provider-failure")) return EFI_ACCESS_DENIED;
  provider_live = FALSE;
  return EFI_SUCCESS;
}
static EFI_STATUS EFIAPI install_tree(EFI_GUID *guid, VOID *tree) {
  assert(guid == &gFdtTableGuid);
  if (tree == original && mode("restore-failure")) return EFI_OUT_OF_RESOURCES;
  if (tree != original && mode("publish-failure")) return EFI_OUT_OF_RESOURCES;
  current_tree = tree;
  return EFI_SUCCESS;
}
static EFI_STATUS EFIAPI start_image(EFI_HANDLE handle, UINTN *bytes, CHAR16 **data) {
  INT32 length;
  UINTN size = 0;
  assert(handle == child && child_live && provider_live);
  assert(current_tree != original);
  assert(quiesces == mode("quiesce-success"));
  int chosen = fdt_path_offset(current_tree, "/chosen");
  assert(fdt_getprop(current_tree, chosen, "linux,initrd-start", &length) == NULL);
  assert(fdt_getprop(current_tree, chosen, "linux,initrd-end", &length) == NULL);
  assert(mProvider.LoadFile(&mProvider, &mPath.End, FALSE, &size, NULL) == EFI_BUFFER_TOO_SMALL);
  assert(size == INITRD_BYTES);
  ++starts;
  child_live = mode("pre-entry-oom") || mode("reused-handle") || mode("lookup-failure") ||
               mode("identity-failure") || mode("unload-failure");
  if (mode("reused-handle")) replacement.ImageSize = KERNEL_BYTES;
  if (mode("return-success")) return EFI_SUCCESS;
  if (mode("pre-entry-oom") || mode("return-oom")) return EFI_OUT_OF_RESOURCES;
  return EFI_LOAD_ERROR;
}
static EFI_STATUS EFIAPI locate_handles(EFI_LOCATE_SEARCH_TYPE search, EFI_GUID *guid,
                                       VOID *key, UINTN *count, EFI_HANDLE **out) {
  assert(search == ByProtocol && guid == &gEfiLoadedImageProtocolGuid);
  if (mode("lookup-failure")) return EFI_OUT_OF_RESOURCES;
  if (mode("no-images")) return EFI_NOT_FOUND;
  *count = child_live ? 2 : 1;
  live_handles = malloc(*count * sizeof(EFI_HANDLE));
  assert(live_handles != NULL);
  live_handles[0] = (EFI_HANDLE)(UINTN)0x9999;
  if (child_live) live_handles[1] = child;
  *out = live_handles;
  return EFI_SUCCESS;
}
static EFI_STATUS EFIAPI unload_image(EFI_HANDLE handle) {
  // Any probe or unload of a handle already released by firmware fails here.
  assert(handle == child && child_live && !mode("reused-handle"));
  ++unloads;
  if (mode("unload-failure")) return EFI_DEVICE_ERROR;
  child_live = FALSE;
  return EFI_SUCCESS;
}
static EFI_STATUS EFIAPI stall(UINTN microseconds) {
  assert(provider_live && mInitrd != NULL);
  if (mode("restore-failure")) {
    assert(current_tree == tree_copy && !copy_freed);
  } else if (mode("provider-failure")) {
    assert(current_tree == original && copy_freed);
  } else {
    assert(mode("lookup-failure") || mode("identity-failure") || mode("unload-failure"));
  }
  longjmp(stopped, 1);
}
static EFI_STATUS audit(VOID) { return mode("audit-failure") ? EFI_COMPROMISED_DATA : EFI_SUCCESS; }

static EFI_STATUS EFIAPI quiesce(VOID) {
  assert(child_live && provider_live && current_tree == tree_copy && mInitrd != NULL);
  assert(starts == 0);
  ++quiesces;
  return mode("quiesce-failure") ? EFI_TIMEOUT : EFI_SUCCESS;
}

static void make_tree(void) {
  assert(fdt_create_empty_tree(original, sizeof(original)) == 0);
  int chosen = fdt_add_subnode(original, 0, "chosen");
  assert(chosen >= 0);
  assert(fdt_setprop_u64(original, chosen, "linux,initrd-start", 0x50000000) == 0);
  assert(fdt_setprop_u64(original, chosen, "linux,initrd-end", 0x55000000) == 0);
  current_tree = original;
}

static void check_tree_validation(void) {
  LINUX_TREE tree = {0};
  unsigned char saved[sizeof(original)];
  make_tree();
  memcpy(saved, original, sizeof(saved));
  assert(PublishLinuxTree(&tree, TRUE) == EFI_SUCCESS);
  assert(current_tree == tree.Copy && memcmp(saved, original, sizeof(saved)) == 0);
  assert(RestoreLinuxTree(&tree) == EFI_SUCCESS && tree.Copy == NULL);
  assert(RestoreLinuxTree(&tree) == EFI_SUCCESS);

  int chosen = fdt_path_offset(original, "/chosen");
  assert(fdt_setprop_u32(original, chosen, "linux,initrd-start", 0x50000000) == 0);
  assert(fdt_setprop_u32(original, chosen, "linux,initrd-end", 0x55000000) == 0);
  assert(PublishLinuxTree(&tree, TRUE) == EFI_SUCCESS);
  assert(RestoreLinuxTree(&tree) == EFI_SUCCESS);
  assert(fdt_delprop(original, chosen, "linux,initrd-end") == 0);
  assert(PublishLinuxTree(&tree, TRUE) == EFI_COMPROMISED_DATA);
  assert(PublishLinuxTree(&tree, FALSE) == EFI_COMPROMISED_DATA);
  assert(fdt_delprop(original, chosen, "linux,initrd-start") == 0);
  assert(PublishLinuxTree(&tree, TRUE) == EFI_COMPROMISED_DATA);
  assert(PublishLinuxTree(&tree, FALSE) == EFI_SUCCESS);
  assert(RestoreLinuxTree(&tree) == EFI_SUCCESS);
}

int main(int argc, char **argv) {
  assert(argc == 2);
  scenario = argv[1];
  EFI_BOOT_SERVICES services = {
    .HandleProtocol = handle_protocol, .CalculateCrc32 = crc32,
    .LoadImage = load_image, .LocateDevicePath = locate_path,
    .InstallMultipleProtocolInterfaces = install_provider,
    .UninstallMultipleProtocolInterfaces = remove_provider,
    .InstallConfigurationTable = install_tree, .StartImage = start_image,
    .LocateHandleBuffer = locate_handles, .UnloadImage = unload_image, .Stall = stall
  };
  gBS = &services;
  make_tree();
  if (mode("tree-validation")) {
    check_tree_validation();
  } else {
    BOOLEAN must_stop = mode("restore-failure") || mode("provider-failure") ||
                        mode("lookup-failure") || mode("identity-failure") || mode("unload-failure");
    if (setjmp(stopped) == 0) {
      CHAR16 options[] = L"rdinit=/umi-efi";
      BOOLEAN requires_quiesce = mode("quiesce-success") || mode("quiesce-failure") || mode("publish-failure");
      EFI_STATUS status = LaunchProbe(NULL, NULL, options, sizeof(options), audit,
                                      requires_quiesce ? quiesce : NULL, TRUE);
      assert(!must_stop);
      EFI_STATUS expected = EFI_LOAD_ERROR;
      if (mode("return-success")) expected = EFI_ABORTED;
      if (mode("return-oom") || mode("pre-entry-oom") || mode("publish-failure")) expected = EFI_OUT_OF_RESOURCES;
      if (mode("audit-failure")) expected = EFI_COMPROMISED_DATA;
      if (mode("quiesce-failure")) expected = EFI_TIMEOUT;
      assert(status == expected);
      assert(current_tree == original && !provider_live && mInitrd == NULL);
      assert(!tree_copy || copy_freed);
      assert(quiesces == (mode("quiesce-success") || mode("quiesce-failure")));
      assert(!mode("quiesce-failure") || starts == 0);
      assert(unloads == (mode("pre-entry-oom") || mode("audit-failure") || mode("publish-failure") ||
                         mode("quiesce-failure")));
    } else {
      assert(must_stop);
      // Release allocations retained by the intentionally halted launcher.
      current_tree = original;
      if (tree_copy && !copy_freed) FreePool(tree_copy);
      free(live_handles);
      FreePages(mInitrd, EFI_SIZE_TO_PAGES(INITRD_BYTES));
      mInitrd = NULL;
    }
  }
  printf("PASS: %s\n", scenario);
  return 0;
}
