# Umi CSOT 的 Linux 7.3.10 EFI 接管与最终内存图

日期：2026-12-23

范围：一次 [7.3.10 通用候选](README.md) 的 Fastboot RAM 临时启动，以及探针退出后原系统的 USB 枚举。

主机 UTC+8 11:54:46 开始采集，11:54:47 发送镜像，11:54:49 Fastboot 以 0 退出。COM7 于 11:54:58 连接，11:55:33 断开。11:57:06 从 COM11 的当前启动 journal 收到已安装系统的 `Linux version 7.3.10-csot-sm8250`。

COM7 收到 17 份完整报告。每份均报告 `7.3.10-csot-generic`、本候选的 Linux 提交与 Image 摘要、Project Silicium EFI 2.7，以及 `EFI_RAM2 pid=1 cmdline=yes sysfs=yes chosen=yes outer=no`。USB ACM 绑定 `a600000.usb` 并进入 `configured`。DSI-1 已连接并启用，DRM 模式为 1080×2340 @ 90 Hz，CSOT 背光读回 1500/2047。显示数据来自内核与 sysfs。

## 最终 EFI 内存图

17 份报告的内存段逐字节一致。Linux 在 `/chosen` 读到映射起点 `0x9abe4040`、大小 `0xe40`、描述符长度 `0x30`、格式版本 1。记录有 76 条描述符，页边界有效、彼此无重叠，数量与 `0xe40 / 0x30` 一致。

按活设备树 `/reserved-memory` 的 2 地址单元、2 大小单元解码。对比覆盖到的每个 4 KiB EFI 页，20 个 `no-map` 固定元组全部由 `EfiReservedMemoryType` 覆盖。第 21 个固定元组 `dfps-data`，范围 `[0x9e300000, 0x9e400000)`，由 `EfiBootServicesData` 覆盖。固定元组无空洞、重叠或类型不匹配。另一个动态元组 `fastrpc` 请求 32 MiB 可复用内存，Linux 的 CMA 记录表明它实际分配了 `[0xde000000, 0xe0000000)`，该区间在 EFI 表中属于 `EfiConventionalMemory`，在 Linux `/proc/iomem` 中落在 System RAM。

锁定复位库的 SPMI 首次访问 `0x0c440000`、PS_HOLD `0x0c264000` 与 IMEM cookie `0x146bf65c` 均未被本次的任何 EFI 描述符覆盖。此次使用 `efi=debug,noruntime`，三处地址的映射缺口为 R-003 的排查线索。需用启用 Runtime Services 的独立运行核对虚址转换和首个故障地址。

## 原始证据

本地 `out/uefi-linux-73-r2/device-20261223-115446/` 保留 Fastboot 输出和退出码、USB 原始字节、最终完整帧、逐区间比对、原系统 journal 样本及 `SHA256SUMS`。

| 文件 | SHA-256 |
| --- | --- |
| `fastboot.log` | `2c5e289c818288f32af0a08934726b46eca49686c68164e618444e48e48b1593` |
| `usb.raw`（382287 字节） | `6eac16ce3f39ce8db7c572480e69fc366adffa0c93bfc01c9ad72dffeab40a25` |
| `last-report.txt` | `c48a48711d53133c55b42987bd509f08f7cd3a29478e515a017c16c951dc8cc8` |
| `memory-audit.txt` | `9a8bb2ef2c1ac8d7571bd6f4bc9df453f2d4c894d21ef0dfd8a65c7d5ef5f316` |
| `returned-system.raw` | `60ade58c28e1ab80b779f0664f79a078b712f981f42165cdd4550fd26e577950` |

```umi-evidence
level: L3
claim: Umi CSOT 使用通用 7.3.10 候选经 EFI 进入独立 initramfs 的 PID 1，USB ACM 捕获并核对最终 EFI 内存图与 21 个固定保留区
result: PASS
date: 2026-12-23
environment: Windows PowerShell，Fastboot 37.0.4，pyserial 3.5，Project Silicium EFI 2.7
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-linux-73
source_sha: b1552462b6171a05b76e6f32f1622b7468d8dc16
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: generic CSOT 90 Hz，umiLinux DEBUG CLANGPDB AARCH64
toolchain: GCC 13.3.0，GNU binutils 2.42，pahole 1.25，clang 18.1.3
config: 基线加 README 所列构建补丁，source.patch SHA-256 78e99048c6671f762bd0182a16c2382600b87353dad6e535c1b409fa8d753ee5，rdinit=/umi-efi umi_efi=ram2 efi=debug,noruntime
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 用户在本次会话明确授权 Fastboot 验收并确认设备已接入 Fastboot，执行一次 RAM 临时启动
artifact_sha256: 0bf38b46ecdfa8a9f9d0453fc9f4bb0a0ddc169cd5d943ad253cb61a949d0472
commands: capture-usb-console.py usb.raw，fastboot boot Umi-Linux-EFI-73.img，python -B verify.py
exit: 0
scope: Fastboot 和主机逐帧校验均返回 0。验证涵盖 PID 1、USB 回传、固定保留区页类型和动态 fastrpc 分配
not_covered: MEMRSV 样本、启用 EFI 运行时服务后的复位、实际屏幕扫描刷新率、经 EFI 启动 fnOS、持久安装和 OTA
```
