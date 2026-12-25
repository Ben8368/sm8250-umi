# 当前上下文

核对日期：2026-12-25

本文只维护全局阶段与近期优先级；其余事实见 [GOVERNANCE](GOVERNANCE.md) 指向的权威位置。

## 阶段

独立仓库，维护路径与实验路径见 [ARCHITECTURE](ARCHITECTURE.md)，发布状态见[发布](xiaomi-umi/release.md)。

## 状态摘要

内核、fnOS、OTA 与 UEFI 的验证范围见[能力表](xiaomi-umi/capabilities.md)。

## 近期优先级

1. [WP-13](implementation-plan.md)：[c1193 与缺失清单回退真机复验](xiaomi-umi/evidence/uboot-efi-fallback-ram-20261225.md)。c1193 候选加入充电、电量计、PON 子节点探测、SM8250 时钟和静态 USB profile，主机 ABI/initramfs 通过。PON reboot-mode、电源、显示/GPU/Iris 和网络时序仍需真机复验；更新包 ABI、冷启动、跨重启回滚与 OTA 分开验收。
2. [WP-04/WP-12](implementation-plan.md)：[主备 GPT 与 RAM EFI 交接](xiaomi-umi/evidence/uefi-gpt-mirror-20261224.md)已验；物理 ESP、持久安装与平台独占待验。
3. [WP-09/WP-10](implementation-plan.md)：[WebDAV 修复](known-issues.md)已复验；新镜像冷启动、认证文件访问、FTPS 和 Docker 待验。
