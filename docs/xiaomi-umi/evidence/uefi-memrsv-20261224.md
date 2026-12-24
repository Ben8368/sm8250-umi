# Umi CSOT UEFI v4 MEMRSV 实机审计

日期：2026-12-24。使用已记录的 v4 只读 FDT 诊断镜像进行 Fastboot RAM 临时启动，未写入分区。用户授权进入 Fastboot 并执行临时启动；在审计末页按住音量下键，设备通过 UEFI 温复位回到 ABL Fastboot，再临时启动 pstore 读取器。

UFD1 屏幕 ID `000000000A74A6A9` 的完整 USB 回放帧长 2802 字节，CRC32 `21BDCCC8`。原始串口数据中取得五份一致完整帧，校验器按屏幕 ID、长度和 CRC 解码成功。解码报告显示 ABL 与 EFI FDT 指针不同但字节相同，各 527685 字节、CRC32 `9AAAF98A`；两棵树各有 3 个 RAM 元组、21 个固定元组和 1 个动态申请，MEMRSV 均为 0，映射错误均为 0。fastrpc 候选窗口为 `[0xc0000000, 0xc2000000)`；探针未分配该窗口。

原始日志和解码报告保留在本机忽略目录 `out/uefi-memrsv-20261224/`。完整帧验证退出码为 0。

| 本地实物 | SHA-256 |
| --- | --- |
| v4 诊断 RAM 镜像 | `b1f8e87a220edf8fadd022c57068c439653f041f42ef551517dc136ac462c288` |
| pstore 读取器镜像 | `ff8e0609216cf8ea56c4f9067416161cd63d55a513047db37ed87ce774213b13` |
| USB 原始串口采集 | `47cacf9842131e176b302f0d2650655a5a63165e0e0986238f40f3ff1ffe858f` |
| 解码审计报告 | `6bca0df849ce029ac61d76c6ed5cdcfd62ba5a7e5642f6aa97b3f7ba275e4e5e` |

```umi-evidence
level: L3
claim: Umi CSOT v4 UEFI FDT 审计完整回放通过，ABL 与 EFI 树均报告 MEMRSV=0 且 21 个固定区间无映射错误
result: PASS
date: 2026-12-24
environment: Windows PowerShell，Fastboot 37.0.4-17106620，USB ACM COM7，Project Silicium EFI 2.7
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-reservation-audit
source_sha: 5b59f27a537774ce2322610b96a40d2d80f878aa
linux_sha: 4700e3adf3b24b39dd4929e9c6d62811ba3ccea8
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64，corrected v3 FD 与 v4 relay，CSOT90 pstore reader
toolchain: Fastboot 37.0.4-17106620，Python 3.14.2，pyserial 3.5，固件构建沿用锁定 v4 产物
config: v4 诊断镜像及 pstore reader 均按本记录前的锁定哈希运行；UFD1 帧 ID 000000000A74A6A9，2802 字节，CRC32 21BDCCC8
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮对话中用户明确授权 Fastboot RAM 临时启动和验收，并确认在 UEFI 末页按住音量下键后 Fastboot 出现
artifact_sha256: b1f8e87a220edf8fadd022c57068c439653f041f42ef551517dc136ac462c288
commands: umi-power fastboot; fastboot boot v4 recorder; UEFI warm reset to ABL Fastboot; fastboot boot pstore reader; verify-fdt-replay.py uefi-replay.raw 000000000A74A6A9 uefi-replay.fdt.txt
exit: 0
scope: UEFI v4 FDT audit and complete pstore USB replay; matching ABL/EFI trees; 21 fixed ranges; zero MEMRSV and map errors; fastrpc candidate only
not_covered: UFS DMA ownership or mapping, physical GPT/ESP, actual fastrpc allocation, Linux EFI handoff, persistent installation, GRUB, fnOS and OTA
```
