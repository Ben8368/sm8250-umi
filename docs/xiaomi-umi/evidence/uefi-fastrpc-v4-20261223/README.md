# UEFI v4 动态申请审计

日期：2026-12-23

范围：小米 10 Umi CSOT 的退出前内存图、USB 回放及主机验证。两次 Fastboot 临时启动均未刷写分区。手机没有通过 EFI 启动 Linux。

## 真机回放

沿用[修正版 v3](../uefi-reservations-v3-20261222/README.md) 的 BootShim、固件 FD 和 CSOT DTB，仅 RAM FAT 与 Android 镜像 ID 改变。两次启动前均确认单一目标、Umi、已解锁和 bootloader Fastboot。用户授权两次 RAM 启动，提供屏幕 ID `000000002B371D47`。主机再次观察到 Fastboot 后启动 pstore 读取器，未独立确认实体按键动作。

COM7 于 09:44:00（UTC+8）连接，09:44:33 断开。原始数据含同一次审计的 16 个完整副本，逐帧校验 2802 字节及 CRC32 `A00479AE`，解码文本一致。最终收到报告结束标记。读取器通过 ABL 启动历史 Linux 6.18.65-csot90-sm8250，不能据此认定 EFI 接管或断开后的系统状态。

| 检查 | 本轮结果 |
| --- | --- |
| ABL 与 EFI 树 | 唯一 EFI 条目，两地址不同、内容相同，各 527713 字节，CRC32 `7F53590F` |
| 退出前映射 | 每棵树 3 个 RAM 元组、21 个固定元组，0 个映射错误，0 个 MEMRSV。RAM 和固定区间与 v3 一致 |
| fastrpc | 两棵树各 1 个动态请求，均为 FIT。可复用 shared-dma-pool，32 MiB，4 MiB 对齐，允许区间 [0, 0xffffffff) |
| 首个候选 | [0xc0000000, 0xc2000000)，在同一 RAM 元组内，与所有固定区间分离，探针检查了每页的 EFI 常规内存覆盖 |

主机按固件静态表投影时首个候选为 [0x98c00000, 0x9ac00000)，位于 DXE 堆。将堆模拟为占用后得到与实机相同的候选。回放没有记录各落选页的状态，无法据此确定差异原因。候选没有被分配或写入设备树。加载内核和 initramfs 后仍需核实最终内存图、退出后保护和实际分配，R-003 开放。

## 构建与证据索引

本地 out/uefi-v4 保留构建、校验、QEMU 和设备日志。source.patch 包含相对基线的诊断实现、打包和测试源码，含独立的 C 测试文件，不含文档。原始设备日志仅本地保留。

| 文件或输入 | SHA-256 |
| --- | --- |
| source.patch | `7262197e5a1d096a4b9b730d71b1175257638392684ab6e049fb63571f9a717d` |
| 构建 overlay-manifest.json | `4f1799dfdd0c307f212df69eb930df30c48f1941cee19700c839d2b64c3a6e46` |
| 新编译 FD，未用于手机 | `fec3717555d9557673d86214c35a2215f828fcda4e14988b893eed642f3df615` |
| 实测 v3 FD | `cdb0484b52424e0300c35527bfbd88b21ea8983ac3dbee3b27a3cac8ca63f0a9` |
| v4 UmiFdtRelay.efi | `84ab66f0d0f1108bc0068f406eb933dc18435543efcdc210284d64b60a858b93` |
| pstore 读取器 | `ff8e0609216cf8ea56c4f9067416161cd63d55a513047db37ed87ce774213b13` |
| 读取器内核包 | `5971a185589196093eb6894a936f4ddf91ce5cafcf2d55023b52130a3fbce54f` |
| usb.raw | `598d2af1062cdbae6d7f0458366f939ba8cb01adba9d01f6f790a3c5954f681a` |
| usb.raw.events | `bd4f0b94f7f7ea47bef73fc97464c567727c6346ec3949d31f7cd92172aefa75` |
| usb.fdt.txt | `9810436a9e77d24aed00efbe4352b7bf27f1b2ae8a3866c141cfd62005edd3e1` |

QEMU virt 的独立应用测试使用 Ubuntu QEMU_EFI.fd。合成树得到 [0x40000000, 0x42000000)，对齐改成 2 MiB 后报告 CONSTRAINTS。两次均缺少 ABL HOB，整体审计按预期为 INCOMPLETE。非 Umi 回放拒写和横屏翻页通过。

```umi-evidence
level: L2
claim: v4 诊断构建、包装器与 FAT 回读、离线 DTBO 预检及合成回归
result: PASS
date: 2026-12-23
environment: WSL2 Ubuntu 24.04 x86_64, QEMU 8.2.2 virt, QEMU_EFI.fd SHA-256 d2d1228a664adbaed2148c2661e30c930af9bf09f03b6d5aa2a8bbc9cb5cab43
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-reservation-audit
source_sha: 5b59f27a537774ce2322610b96a40d2d80f878aa
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64
toolchain: clang 18.1.3, GCC 13.3, Python 3.12.3, edk2-pytool-library 0.23.18, edk2-pytool-extensions 0.31.7, mtools 4.0.43, dosfstools 4.2
config: baseline plus source.patch and overlay-manifest.json listed above, v3 wrapper 25d3aea09ad89a6355571d988dbb493b67d26489b26ee6028462c323c0ed4981
artifact_sha256: b1f8e87a220edf8fadd022c57068c439653f041f42ef551517dc136ac462c288
commands: build-linux-ram-experiment.sh, package-ram-experiment.py --verify-only, test-fdt-reservations.py --wrapper-dtb, test-relay-board.py, test-fdt-replay.py, test-diagnostics-qemu.sh, package-ram-diag.py --relay, check-installed-dtbo.py 11 --protect-live
exit: 0
scope: 固件和应用编译，实测封装仅更新 FAT 和镜像 ID，DTBO 第 11 项，合成动态申请与固定区间、回放、横屏
not_covered: 新编译 FD 的设备运行、Linux EFI 接管
```

```umi-evidence
level: L3
claim: v4 诊断临时启动与回放，退出前 21 个固定区间和 fastrpc 候选窗口
result: PASS
date: 2026-12-23
environment: Windows PowerShell 7.7, USB ACM COM7, bootloader Fastboot
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-reservation-audit
source_sha: 5b59f27a537774ce2322610b96a40d2d80f878aa
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
linux_sha: 4700e3adf3b24b39dd4929e9c6d62811ba3ccea8
profile: umiLinux DEBUG CLANGPDB AARCH64, corrected v3 FD and v4 relay, historical CSOT90 reader
toolchain: fastboot 37.0.1-15733141, Python 3.14.2, pyserial 3.5, clang 18.1.3
config: baseline plus source.patch listed above, wrapper DTB SHA-256 ebce30e2eb15bb777602c41bc25a44ecc455b34b6453cb582e4b69c18d7ad2f4
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮用户明确授权两次临时启动，提供屏幕 ID 000000002B371D47
artifact_sha256: b1f8e87a220edf8fadd022c57068c439653f041f42ef551517dc136ac462c288
commands: fastboot devices/getvar, capture-usb-console.py, fastboot boot recorder, fastboot boot reader, verify-fdt-replay.py usb.raw 000000002B371D47 usb.fdt.txt
exit: 0
scope: 两次临时启动、按屏幕 ID 完整回放和退出前审计。退出码对应两次 Fastboot 启动和帧校验，持续采集器在串口断开后由主机停止
not_covered: 实际动态分配、MEMRSV 实机样本、实体按键独立确认、手机 EFI Stub、ExitBootServices、内核接管、fnOS、OTA
```

## QEMU virt 的 Linux EFI 交接

使用[历史 CSOT90 暂存包](../uefi-entry-probes-20261204/README.md)的 LINUX.EFI 和 INITRD.GZ。QEMU 通过 `-kernel` 和 `-initrd` 分别提供文件，使用自身的 QEMU_EFI.fd 和 virt 设备树。没有把 Umi 的 BASE.DTB 传给虚拟机。此处固件与手机实测的 v3 FD 不同。

首次串口试验只有固件输出。换用 cortex-a57 后，串口记录到 EFI Stub 从 LINUX_EFI_INITRD_MEDIA_GUID 加载 initrd、使用配置表中的 DTB 和准备退出 Boot Services，同时报告 EFI_RNG_PROTOCOL 不可用。串口退出提示单独不足以证明内核接管。归档内核未启用 PL011，尝试 hvc0 和 VirtIO GPU 也没有看到内核接管后的可用输出。保留这些尝试的日志和截图。

使用 ramfb 后观察到内核及 PID 1。初次保留早期控制台时文字有重影，随后用[采集脚本](../../../../boot/loaders/edk2/capture-linux-efi-qemu.py)独立复跑并检查画面。frame-06.ppm 显示内核启用 EFI 帧缓冲、注册 efi_pstore、释放 12212K initrd 内存、执行 /umi-probe，PID 1 报告 6.18.65-csot90-sm8250 及 proc=1、sysfs=1。虚拟机缺少 Umi 背光和 USB 设备控制器，未验收手机外设。未直接记录最终内存图或 ExitBootServices 返回值。

本地 out/uefi-v4/linux-virt 保留早期尝试，linux-qemu 保留脚本复跑及 SHA256SUMS。采集脚本后于手机实测添加，摘要单列，不在 source.patch 内。脚本只负责采集，需人工核对画面。

```umi-evidence
level: L2
claim: QEMU virt 通过自身 EFI 固件和独立 initramfs 运行归档 CSOT90 内核到探针 PID 1
result: PASS
date: 2026-12-23
environment: WSL2 Ubuntu 24.04 x86_64, QEMU 8.2.2 virt acpi=off cortex-a57 1024 MiB ramfb, QEMU_EFI.fd SHA-256 d2d1228a664adbaed2148c2661e30c930af9bf09f03b6d5aa2a8bbc9cb5cab43
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-reservation-audit
source_sha: 5b59f27a537774ce2322610b96a40d2d80f878aa
linux_sha: 4700e3adf3b24b39dd4929e9c6d62811ba3ccea8
profile: archived CSOT90 6.18.65 RAM probe, console=tty0 rdinit=/umi-probe loglevel=7 panic=5
toolchain: Python 3.12.3, mtools 4.0.43, QEMU 8.2.2, Ubuntu EFI 2024.02-2ubuntu0.10
config: source.patch plus capture-linux-efi-qemu.py SHA-256 719d54b2cdedb24c323dcf6343680492145ebfcc14fdcabdde23ec1a2ea7a25e, INITRD.GZ SHA-256 3c2b829ff46b7e3a572e466faaa35e966281d59a6dba1f4d60150de6e054f78a
artifact_sha256: 9b7fee5c5c08ab1b0b7a65cff7a107869f5fd78af74ed8a0218af49c1a95cd76
commands: python3 -B capture-linux-efi-qemu.py stage.fat QEMU_EFI.fd NEW_EVIDENCE_DIR, sha256sum -c SHA256SUMS, visual inspection of frame-06.ppm
exit: 0
scope: 复用已构建的 LINUX.EFI，在 QEMU 中观察到 EFI 帧缓冲、内核及探针 PID 1。frame-06.ppm SHA-256 9943b3cfd9929ba9f876948a06cca63bef594ea133e22755fc6149049eeaa6da
not_covered: 新内核编译、Umi 固件与 RAM FAT 驱动、手机 EFI 接管、最终内存图、fastrpc 实际分配、fnOS、OTA
```
