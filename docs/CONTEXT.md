# 当前上下文

核对日期：2026-12-25

本文只维护全局阶段与近期优先级；其余事实见 [GOVERNANCE](GOVERNANCE.md) 指向的权威位置。

## 阶段

独立仓库，维护路径与实验路径见 [ARCHITECTURE](ARCHITECTURE.md)，发布状态见[发布](xiaomi-umi/release.md)。

## 状态摘要

内核、fnOS、OTA 与 UEFI 的验证范围见[能力表](xiaomi-umi/capabilities.md)。

## 近期优先级

1. [WP-13](implementation-plan.md)：[动态槽双内核 RAM 记录](xiaomi-umi/evidence/uboot-efi-slots-20261225.md)。下一步验证更新包 ABI、驱动重建和回滚，复查网络等待超时。冷启动、安装器和 OTA 分开验收。
2. [WP-04/WP-12](implementation-plan.md)：[主备 GPT 与 RAM EFI 交接](xiaomi-umi/evidence/uefi-gpt-mirror-20261224.md)已验；物理 ESP、持久安装与平台独占待验。
3. [WP-09/WP-10](implementation-plan.md)：[WebDAV 修复](known-issues.md)已复验；新镜像冷启动、认证文件访问、FTPS 和 Docker 待验。
