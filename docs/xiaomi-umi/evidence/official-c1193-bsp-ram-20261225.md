# c1193 BSP 候选真机 RAM 验收

时间：主机 `UTC+08:00` 2026-12-25 至 26 日  
范围：Umi CSOT 的 EFI 槽交接、USB 网络、面板观察和原生恢复

使用[构建记录](official-c1193-bsp-build-20261225.md)中的候选。通过 SSH 确认初始为原生
`7.3.10-csot-sm8250`，备份原模块树、网络文件和槽清单。原 current 成为本轮 previous。
部署前核对槽、模块归档与网络归档摘要。Fastboot 从 RAM 启动 U-Boot 和恢复镜像，
本轮没有向设备刷写镜像。原始日志保留在本机 `out/umi-c1193-efi-acceptance-20261225/`。

| 项目 | 结果 | 现场证据 |
| --- | --- | --- |
| U-Boot EFI 槽交接 | PASS | `fastboot boot` 成功，约 38 秒后 USB ACM 枚举。完整 `UMI_BOOTLOG/1` 帧报告内核 `6.18.18.c1193-trim`、Btrfs 和 `trim_init`、`trim_nginx`、`usersrv` active |
| 显示 | FAIL | 用户在 c1193 启动后现场观察到花屏。需要核对 simple-framebuffer 的布局和 MSM DRM 接管 |
| USB 网络 | FAIL | Windows 续租获得 `172.16.42.2/24`，DHCP 服务器为 `172.16.42.1`，无网关或 DNS。SSH 和 WebUI 超时，串口仍报告设备侧地址和服务 active |
| 充电与电池保护 | BLOCKED | SSH 不可达，本轮未读取 power_supply、ADC 和 Type-C 运行态 |
| PON reboot-mode | NOT RUN | 本轮由人工按键返回 Fastboot，未从 c1193 执行带 `bootloader` 参数的重启 |
| 启动等待 | BLOCKED | 已部署 15 秒等待上限，未取得本次等待单元的实测退出状态和时序 |

## 恢复结果

物理重启后，ACM 确认已回到 `7.3.10-csot-sm8250`，原生 DTBO 索引为 11，面板 ID 为
`0B`。USB 链路取得租约，抓包观察到两端 ARP 请求与响应以及发往 SSH 的 TCP SYN，
仍未收到 SSH 响应。多次从 RAM 启动原生恢复镜像后，ACM 只收到正常启动摘要，
没有收到恢复校验帧。临时配置、模块及清单的恢复仍为 BLOCKED，原件保存在
设备 `/var/tmp/umi-c1193-acceptance-bsp-1225/`，SSH 与 WebUI 仍不可达。原生内核
重新运行和启动摘要中的服务状态不足以确认文件还原。

```umi-evidence
level: L3
claim: c1193 BSP 候选经 U-Boot EFI RAM 槽启动，实机显示及 USB 网络未通过验收
result: FAIL
date: 2026-12-25
environment: Windows USB NCM/ACM 与 Fastboot，Umi EFI 启动，物理面板观察
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-fnos-efi-slots
source_sha: f725d2292331bcb14ad45a9adeb06a9dbe998b5d
linux_sha: 3318f10fa28986dc5767444de585e00369c4ace3
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: experimental-fnos-c1193 / efi-slots / Umi CSOT
toolchain: Windows Fastboot、USB ACM、OpenSSH；编译工具链见候选构建记录
config: 工作树构建，audit.json 绑定输入与载荷，槽摘要 cf9c64f0ab1c235dc0e64997cc4932f0578efff5eb811019d1052c25a90996ad
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮对话中的用户真机验收授权
artifact_sha256: 582d6262da2a387063a551baccf43a0b33a96ce708a4594f235f7a18220a4bc3
commands: fastboot boot、USB ACM 启动摘要、ipconfig /renew、SSH、HTTP 探针及现场屏幕观察
exit: 0
scope: 退出码来自 fastboot boot；面板与网络由独立观察判定
not_covered: 充电实测、PON 重启参数、无 USB 主机、冷启动、持久安装与 OTA
```
