# Umi EFI 运行时温复位复核

日期：2026-12-23

范围：复核 [RAM 启动](device.md)中同一次 7.3.10 候选的 EFI 温复位入口。
输入、授权、内存图与启动时间见该记录。

已安装系统重新枚举后，通过用户授权的 SSH 账号只读检查。归档目录当时为空，
当前启动的 `systemd-pstore` 日志记录了 `console-ramoops-0` 已归档。
从该日志条目的 `FILE` 字段读取两次，得到相同的 76,199 字节及 SHA-256。
使用 `journalctl -b 0 -t systemd-pstore --all -o json` 可读取完整字段。
设备的临时文件清理规则对归档设置 14 天保留期，启动时设备时钟曾为
2025 年，随后校时。清理服务已运行，文件消失的具体原因未记录。

归档中的连续记录如下

```text
[   36.959761] UMI_PROBE: EFI_RUNTIME requesting warm reset
[   37.236293] reboot: Restarting system
[   37.243865] umi_efi_reset_type: (virt_efi_reset_system+0x0/0x128) type=1
[   37.250734] umi_efi_reset: (virt_efi_reset_system+0x0/0x128)
```

完整归档未见 `umi_restart_fallback`、内核崩溃或重启返回记录。
跟踪校验器退出 0。结合 [USB 重新枚举记录](device.md)，本轮通过 EFI
温复位请求与入口调用，并返回已安装系统。未独立测量硬件复位电源时序。

| 文件 | SHA-256 |
| --- | --- |
| console-ramoops-0 | `2e567de77be4cf0df1a22574f51ade4c14bafe6b247aaf24d52ffbc8792633e7` |
| Umi-EFI-Warm.img | `f27de6ff0ca0234b846ae3c5c021be9a19a0ed618b31dc2aa071d03bc7cb943d` |

```umi-evidence
level: L3
claim: Umi CSOT 的 7.3.10 RAM 候选进入 EFI 温复位入口并返回已安装系统
result: PASS
date: 2026-12-23
environment: Windows PowerShell、Fastboot、USB ACM、SSH、Linux 7.3.10、Project Silicium EFI 2.7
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
authorization: 用户明确授权本次 Fastboot 临时启动并提供只读日志回收所需的 SSH 访问
artifact_sha256: f27de6ff0ca0234b846ae3c5c021be9a19a0ed618b31dc2aa071d03bc7cb943d
commands: fastboot boot Umi-EFI-Warm.img，capture-usb-console.py，SSH 读取 systemd-pstore journal FILE，verify-runtime-warm.py
exit: 0
scope: Fastboot、内存图与温复位跟踪校验返回 0。EFI 类型为 1，未记录 Linux 后备，已安装系统重新枚举。
not_covered: 硬件电源时序、EFI 关机、经 EFI 启动 fnOS、持久安装、OTA
```
