# Umi SMMU v2 调查镜像临时启动

2026-12-24，Umi CSOT 通过 Fastboot 临时启动，未刷写分区。此次采用与[前次 fnOS RAM 启动](uefi-power-fnos-20261223.md)相同的原生 boot 输入。早先主机构建所用的另一套根卷 UUID 与本机实际挂载的根卷不同。

## EFI 交接

USB ACM 回放的本次 journal 记录了 Project Silicium EFI 2.7、Linux 7.3.10-csot-sm8250 和 6.09 秒时执行的 /init。9.88 秒时 Btrfs 首次挂载 sda34，文件系统 UUID 与命令行一致。10.87 秒时 systemd 以 PID 1 运行。此处由 Linux 访问根卷，固件构建关闭了 UFS 接管。

## 取证边界

12.71 秒时 systemd-pstore 把 console-ramoops-0 归档到 /var/lib/systemd/pstore/。133 秒时 systemd-udev-settle 超时。随后 USB 串口可用，dnsmasq 多次报告 umiusb0 缺少地址。截至 09:56:20（UTC+8），主机 NCM 只有链路本地 IPv4 地址，未通过 SSH 取得归档。串口快照没有 v2 调查帧，CRC 校验在该时点为 BLOCKED。需取回该次归档，按[只读调查步骤](../../../boot/loaders/edk2/README.md#read-only-umi-smmu-survey)独立判定。

| 本地物料 | SHA-256 |
| --- | --- |
| 原生 boot 输入 | `d1df9fe38df72d520b716525a20fa5a0c715740a6c53b7535ee133894853f6b2` |
| 设备 EDK2 覆盖源码差异 | `9c0397974e23a64c7a7edb31ee62f61bc9ab611d00cb10238dc9bac5b667579c` |
| 覆盖清单 | `95cc98f51180b8daf88e6afbe28b5be8bcfcdfb3d46eab793d0669b17e9c5c7b` |
| 固件 FD | `2467f770226c4e33406e107403a102e55c44b7f35d840b03e0af1c46cafa8a7e` |
| USB 当前启动快照 | `b6f88da0d6f02de42c9325b779d28737ed0407794648b3dd6499008fd80a9a10` |

```umi-evidence
level: L3
claim: SMMU v2 调查镜像通过 EFI 启动 Linux、挂载 fnOS 根卷并进入 systemd
result: PASS
date: 2026-12-24
environment: Windows Fastboot、USB ACM 当前启动 journal、Project Silicium EFI 2.7
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-ufs-review
source_sha: e4d41068e61b8ba09547cc0ba9bdd98f7d469faf
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64、csot 原生 fnOS RAM
toolchain: clang 18.1.3、GCC 13.3.0、GNU ld 2.42
config: 上表源码差异及覆盖清单，启用 UMI_EFI_SMMU_SURVEY 与运行时复位，关闭 UFS 接管
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 2026-12-24 用户已接入 Fastboot 并要求验证调查镜像
artifact_sha256: 15deb32152e6b0158014480e0467d59990eb4f829dcd596d7c56c2bfe50584e9
commands: fastboot boot、capture-usb-console.py、主机核对本次 EFI、根挂载和 PID 1 日志
exit: 0
scope: 临时启动和串口快照断言通过
not_covered: 调查帧 CRC、上下文库归属、固件读取 UFS、物理 ESP、持久安装、完整服务健康与 OTA
```
