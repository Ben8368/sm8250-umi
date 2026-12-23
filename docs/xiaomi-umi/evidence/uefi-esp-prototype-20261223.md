# Umi EFI 持久启动 ESP 原型

日期：2026-12-23。范围：本地编译、文件型 GPT/FAT32 与 QEMU 启动器验证。
未向真机分区写入数据。

使用固定的测试分区 GUID `12345678-1234-5678-9abc-123456789abc`，
编译 Umi 和 QEMU 启动器，封装原生 fnOS 内核与 initramfs。主机单元测试、
主备 GPT 元数据和 CRC、FAT 检查与文件回读均通过。QEMU virt 使用只读
virtio 磁盘与 Ubuntu AArch64 EDK2 固件，记录如下。

```text
EFI_ESP accepted GPT partition
EFI_RAM2 StartImage
EFI_RAM2 LoadFile2 delivered 11962883 bytes
```

QEMU 在 75 秒后由超时程序结束。该原生 Umi 内核未在 virt 上提供后续
启动日志，故 QEMU 结果只覆盖分区选择与 EFI 交付。Umi 固件仍缺 UFS DXE
与物理 ESP 启动选择，实际持久安装、重启与 OTA 均未验证。测试 GUID 不代表
真机分区标识。

| 物料 | SHA-256 |
| --- | --- |
| 本地实现快照 | `c45f9ea75de2dd94915bcbb54800601b35edbb47ba359ef8ab07b74c5af02594` |
| 构建 overlay 清单 | `1bd5172eb0f1f9208a230757fcdbd485d9d3160541d555612fad4d659fdd13ec` |
| QEMU GPT 镜像 | `62497f1739b61bd86f75eb5873e85cea829b12b577948cba74d608151a2cd91c` |
| Umi GPT 镜像 | `8c08c69599a8a3f29e0748a3392f47c933831f0edf2fb877671406f5671edd66` |
| QEMU 串口记录 | `42b1100a5bbda94c9ee81bf3bf4bad291a2754794fa50ed58342f70d81702cc7` |

```umi-evidence
level: L2
claim: Umi 与 QEMU 的 fnOS ESP 启动器编译及文件型 GPT/FAT32 封装回读通过
result: PASS
date: 2026-12-23
environment: Ubuntu 24.04 WSL、QEMU virt、EDK2 AArch64
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-shutdown-validation
source_sha: 7f8f3de050136705e6d53b1b27156b12b6117769
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64，fnOS ESP 测试 GUID
toolchain: GCC 13.3.0、GNU ld 2.42、clang 18.1.3
config: UMI_EFI_RUNTIME_RESET=1，UMI_EFI_FNOS_ESP_UUID 为测试 GUID；本地实现快照与 overlay 清单见上表
artifact_sha256: 8c08c69599a8a3f29e0748a3392f47c933831f0edf2fb877671406f5671edd66
commands: tools/build/uefi.sh、test-fnos-esp.py、package-fnos-esp.py、QEMU virt
exit: 0
scope: 编译与封装脚本退出 0；QEMU 日志匹配分区选择和 LoadFile2 交付后由超时结束
not_covered: Umi UFS、物理启动选择、原生内核在 QEMU 上启动、持久安装与 OTA
```
