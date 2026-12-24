# Umi 真机主备 GPT 校验与 RAM EFI 交接

2026-12-24，Xiaomi Mi 10（umi，CSOT）。本次在[此前的 bank 73 探针](uefi-ufs-bank73-20261224.md)基础上验证两份 GPT。通过 Fastboot 临时启动，未刷写分区。

## 同一次启动的证据

Fastboot 发送和启动均返回 OKAY，随后设备断开。COM11 用 `J` 采集当前启动的
`UMI_JOURNAL/1`。重启进入原生 fnOS 后，通过 USB SSH 按串口记录的启动 ID
`b2f82b0e-2f41-4c4b-ab01-f2c0c2c7c6d5` 查询持久 journal。
`systemd-pstore[376]` 在启动后 14.697408 秒归档 `console-ramoops-0`，
与串口第 774 行一致。两次读取该记录的 `FILE` 字段逐字节相同（10155 字节）。

以下依启动顺序摘录固件控制台第 177–180 行及串口第 8、1132 行：

```text
UmiEsp: physical UFS GPT read verified
UmiUfs: reserved context bank left at bypass CBAR=00010000 SCTLR=0
UmiUfs: DMA stopped and SMMU routes restored
UmiEsp: booting fnOS from read-only RAM FAT
[    0.000000] umi kernel: efi: EFI v2.7 by Project Silicium
[  136.985767] umi systemd[1]: Reached target basic.target - Basic System.
```

[只读探针](../../../devices/xiaomi/umi/boot/edk2/overlay/LinuxFdtDiag/UmiUfsProbe.h)
分别检查主备表头 CRC、互指位置和可用范围，归一化位置字段后比较表头。
两份分区项数组的预期 CRC 相同，主数组 CRC 通过，备份数组与主数组逐字节相同。
成功标记表示至少一个物理 UFS 整盘通过全部检查。日志未逐项打印 CRC 或标识具体 LUN。

固件停止 DMA 并恢复临时流路由后，从只读 RAM FAT 启动 fnOS。
内核识别 EFI，12.199287 秒首次挂载 `sda34` 的 Btrfs 根卷，systemd 到达
`basic.target`。197.180122 秒 `NetworkManager-wait-online` 失败，USB 未取得
IPv4 地址。SSH 取证发生在随后一次原生启动。bank 73 仍为 bypass，平台独占和
完整交还约定待验。

## 输入与本地留存

构建时基线为 `ac2b29c9a82d934986fbd32cba588d820bb1e3be`。
本地 `source.patch` 与该基线到 `4a9b126032765fd381a7cba8da9606a1cc11bc5b` 的
`git diff --binary --no-ext-diff` 逐字节一致。下表为本机 `out/gpt-mirror/`
中的原件摘要。公开摘录省去设备序列号、网络地址与卷标识。

| 文件 | SHA-256 |
| --- | --- |
| `umi-ufs-bank73-sctlr3-gpt-ram.img` | `f5fd11ecf1272ad82f05a97cf3aabdad02394e05369c61257304df6b41e998c3` |
| `source.patch` | `f2aeec07b1e1fe15a95538d2396b63c4716cb2c4f2bb0949e3e504182d255b2c` |
| `verify.log` | `28116ab191572412abb54b012acfbd8bc5d9cc366db203a952fa6e9de2da53e4` |
| `fastboot.log` | `1f39d57169cc640eaf048e8336805200f6b3f310e63c994311c1e4c5e20017bd` |
| `console-b2f82b0e2f414c4bab01f2c0c2c7c6d5-cbbb5b93a560.raw` | `cbbb5b93a560e3cde76ee683ff8ea67277923d849d569a7c08b238ab7db7b927` |
| `current.raw` | `3cfc1e9ee23cb3c1bdc7120f6a926eaa6a60fa7e470f7c1e1e52a5b4e278dd42` |

```umi-evidence
level: L3
claim: Umi CSOT 真机只读校验物理 UFS 主备 GPT，停止 DMA 后从 RAM FAT 经 EFI 启动 fnOS 至 systemd basic.target
result: PASS
date: 2026-12-24
environment: Xiaomi Mi 10 CSOT，Fastboot 临时启动，COM11 和持久 journal 取证，Linux 7.3.10-csot-sm8250
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-gpt-mirror
source_sha: 4a9b126032765fd381a7cba8da9606a1cc11bc5b
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64，原生 fnOS RAM GPT 探针
toolchain: Ubuntu clang 18.1.3，内核 GCC 13.3.0，GNU ld 2.42
config: UFS 接管、bank 73、EFI 运行时复位开启，无 ESP UUID；fnOS boot.img SHA-256 d1df9fe38df72d520b716525a20fa5a0c715740a6c53b7535ee133894853f6b2
device: Xiaomi Mi 10 (umi)
variant: CSOT
authorization: 2026-12-24 用户会话授权 Fastboot 临时启动、主备 GPT 与 EFI 验证及 SSH 取证，用户重启进入原生 fnOS
artifact_sha256: f5fd11ecf1272ad82f05a97cf3aabdad02394e05369c61257304df6b41e998c3
commands: fastboot boot out/gpt-mirror/umi-ufs-bank73-sctlr3-gpt-ram.img；COM11 J；journalctl -b b2f82b0e2f414c4bab01f2c0c2c7c6d5 -t systemd-pstore -o json --all --no-pager --output-fields=FILE,MESSAGE,_BOOT_ID,_PID
exit: 0
scope: Fastboot 与日志查询退出码为 0；启动判据为同次 pstore 的 GPT、DMA 和 RAM FAT 标记及串口 EFI、Btrfs 与 systemd 记录
not_covered: 所有 LUN、损坏盘真机注入、物理 ESP 启动、写盘、持久安装、平台独占与完整交还、完整服务健康、OTA
```
