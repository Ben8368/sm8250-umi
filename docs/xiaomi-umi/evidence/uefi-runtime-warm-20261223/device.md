# Umi 温复位候选的 RAM 启动

日期：2026-12-23

范围：一台 Umi CSOT 的 7.3.10 EFI RAM 启动与内存图。温复位入口需从
ramoops 归档复核。

用户授权一次 Fastboot 临时启动。启动前识别到单台 `umi`，`unlocked=yes`、
`is-userspace=no`。候选 DTB 与[冷重启候选](../uefi-runtime-reset-20261223/device.md)
已预检的 DTB 字节一致。此次未写分区。

15:11:56（UTC+8）开始 `fastboot boot`，15:11:58 返回 0。COM7 于
15:12:08 连接，15:12:42 断开。采集到 17 个完整报告，验证退出 0。报告确认
EFI 启动至 PID 1、内核身份与重启探针已启用。最终 EFI 表有 75 条描述符，
21 个固定保留区通过，7 个 Runtime MMIO 页均为 UC。Linux 为 fastrpc
分配 `[0xde000000, 0xe0000000)`。15:13:07 COM11 重新连接并输出已安装
`7.3.10-csot-sm8250` 的启动日志。该日志确认归档了 console-ramoops。
USB 断开和重新枚举本身无法区分 EFI 复位与 Linux 后备。

| 文件 | SHA-256 |
| --- | --- |
| Umi-EFI-Warm.img | `f27de6ff0ca0234b846ae3c5c021be9a19a0ed618b31dc2aa071d03bc7cb943d` |
| usb.raw | `ce0a389ef6757981ed1ff262695995dcfcf64aaafe1e1f3d8563583553981ef5` |
| usb.raw.events | `7ef25ba15fb541898cb48ac7c8479b740815c9e2cce3d9863bdde3052b076c12` |

```umi-evidence
level: L3
claim: Umi CSOT 经温复位候选的 EFI RAM 路径启动至 PID 1，内存图通过并重新枚举已安装系统
result: PASS
date: 2026-12-23
environment: Windows PowerShell、Fastboot、USB ACM、Linux 7.3.10、Project Silicium EFI 2.7
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-runtime-power
source_sha: de0800eb0e45739e9a383f9b6fbb5709e6ce4347
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: generic CSOT，umiLinux DEBUG CLANGPDB AARCH64
toolchain: GCC 13.3.0，GNU binutils 2.42，clang 18.1.3
config: 基线加[主机记录](host.md)所列 source.patch，UMI_EFI_RUNTIME_RESET=1，UMI_EFI_RUNTIME_WARM=1
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 用户在本次会话明确授权并确认 Fastboot 已接入
artifact_sha256: f27de6ff0ca0234b846ae3c5c021be9a19a0ed618b31dc2aa071d03bc7cb943d
commands: fastboot boot Umi-EFI-Warm.img，capture-usb-console.py，verify-memory.py
exit: 0
scope: Fastboot 和内存图校验返回 0。已安装系统通过 USB 日志重新枚举。
not_covered: EFI 温复位类型与后备路径需检查 ramoops、关机、持久安装、OTA
```
