# 当前上下文

核对日期：2026-12-25

本文只维护全局阶段与近期优先级；其余事实见 [GOVERNANCE](GOVERNANCE.md) 指向的权威位置。

## 阶段

独立仓库，维护路径与实验路径见 [ARCHITECTURE](ARCHITECTURE.md)，发布状态见[发布](xiaomi-umi/release.md)。

## 状态摘要

内核、fnOS、OTA 与 UEFI 的验证范围见[能力表](xiaomi-umi/capabilities.md)。

## 近期优先级

1. [WP-13](implementation-plan.md)：[c1193 电源和网络复验](xiaomi-umi/evidence/official-c1193-power-network-20261225.md)确认电量计与 PON 绑定，但充电器未绑定，显示初始化报错，USB DHCP 重试仍使 wait-online 超时；验收期间设备改动已在重启后的原生系统中按备份恢复并复核。修复这些问题并另验 PON reboot-mode、跨重启回滚、冷启动、更新包 ABI 与 OTA。
2. [WP-04/WP-12](implementation-plan.md)：[主备 GPT 与 RAM EFI 交接](xiaomi-umi/evidence/uefi-gpt-mirror-20261224.md)已验；物理 ESP、持久安装与平台独占待验。
3. [WP-09/WP-10](implementation-plan.md)：[WebDAV 修复](known-issues.md)已复验；新镜像冷启动、认证文件访问、FTPS 和 Docker 待验。
