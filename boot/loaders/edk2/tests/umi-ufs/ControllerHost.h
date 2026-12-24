// SPDX-License-Identifier: GPL-2.0-only
#pragma once
typedef VOID *EFI_HANDLE;
typedef VOID *EFI_EVENT;
typedef struct { int unused; } EFI_SYSTEM_TABLE;
typedef struct { UINT32 a; uint16_t b, c; UINT8 d[8]; } EFI_GUID;
typedef struct { UINT8 Type, SubType, Length[2]; } EFI_DEVICE_PATH_PROTOCOL;
typedef struct { EFI_DEVICE_PATH_PROTOCOL Header; EFI_GUID Guid; } VENDOR_DEVICE_PATH;
typedef struct { UINT32 Opcode, Arg1, Arg2, Arg3; } EDKII_UIC_COMMAND;
typedef struct _EDKII_UFS_HC_DRIVER_INTERFACE EDKII_UFS_HC_DRIVER_INTERFACE;
struct _EDKII_UFS_HC_DRIVER_INTERFACE {
  EDKII_UFS_HOST_CONTROLLER_PROTOCOL *UfsHcProtocol;
  EFI_STATUS (*UfsExecUicCommand)(EDKII_UFS_HC_DRIVER_INTERFACE *, EDKII_UIC_COMMAND *);
};
typedef enum { EdkiiUfsHcPreHce, EdkiiUfsHcPostHce, EdkiiUfsHcPreLinkStartup,
  EdkiiUfsHcPostLinkStartup } EDKII_UFS_HC_PLATFORM_CALLBACK_PHASE;
typedef struct {
  UINT32 Version;
  VOID *OverrideHcInfo;
  EFI_STATUS (*Callback)(EFI_HANDLE, EDKII_UFS_HC_PLATFORM_CALLBACK_PHASE, VOID *);
  int RefClkFreq;
  BOOLEAN SkipHceReenable, SkipLinkStartup;
} EDKII_UFS_HC_PLATFORM_PROTOCOL;
#define EDKII_UFS_HC_PLATFORM_PROTOCOL_VERSION 3
#define EdkiiUfsCardRefClkFreqObsolete 3
#define BIT0 1U
#define BIT3 8U
#define HARDWARE_DEVICE_PATH 1
#define HW_VENDOR_DP 4
#define EfiGcdMemoryTypeNonExistent 0
#define EfiGcdMemoryTypeMemoryMappedIo 2
#define EFI_NOT_READY 7
#define EFI_TIMEOUT 8
#define EFI_NOT_STARTED 9
#define EVT_SIGNAL_EXIT_BOOT_SERVICES 1
#define EVT_NOTIFY_SIGNAL 2
#define TPL_NOTIFY 3
static inline void HostDebug(UINTN level, const char *format, ...) { (void)level; (void)format; }
#define DEBUG(x) do { if (0) HostDebug x; } while (0)
#define DEBUG_ERROR 1
#define DEBUG_INFO 2
extern EFI_GUID gEfiDevicePathProtocolGuid, gEdkiiUfsHcPlatformProtocolGuid, gEdkiiUfsHostControllerProtocolGuid;
UINT8 MmioRead8(UINTN);
uint16_t MmioRead16(UINTN);
UINT32 MmioRead32(UINTN);
UINT64 MmioRead64(UINTN);
VOID MmioWrite8(UINTN, UINT8);
VOID MmioWrite16(UINTN, uint16_t);
VOID MmioWrite32(UINTN, UINT32);
VOID MmioWrite64(UINTN, UINT64);
VOID MicroSecondDelay(UINTN);
VOID SetDevicePathNodeLength(EFI_DEVICE_PATH_PROTOCOL *, UINTN);
VOID SetDevicePathEndNode(EFI_DEVICE_PATH_PROTOCOL *);
