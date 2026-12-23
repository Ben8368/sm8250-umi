# 当前上下文

核对日期：2026-12-23

本文只维护全局阶段与近期优先级；其余事实见 [GOVERNANCE](GOVERNANCE.md) 指向的权威位置。

## 阶段

独立仓库，维护路径与实验路径见 [ARCHITECTURE](ARCHITECTURE.md)，发布状态见[发布](xiaomi-umi/release.md)。

## 状态摘要

内核、fnOS、OTA 与 UEFI 的验证范围见[能力表](xiaomi-umi/capabilities.md)。

## 近期优先级

1. [WP-04](implementation-plan.md) 已通过 [7.3.10 EFI 冷重启](xiaomi-umi/evidence/uefi-runtime-reset-20261223/device.md)、[温复位](xiaomi-umi/evidence/uefi-runtime-warm-20261223/reset.md)及[关机与 fnOS RAM 启动](xiaomi-umi/evidence/uefi-power-fnos-20261223.md)。R-003 已关闭，MEMRSV 真机样本和持久启动仍待验证。
2. [WP-09/WP-10](implementation-plan.md)：WebDAV 首次开启等待与默认传输问题已完成设备运行时修复和单击复验，见[已知问题](known-issues.md)。新镜像冷启动、认证文件访问、FTPS 和配置存储后的 Docker 仍待验证。
3. [WP-03](implementation-plan.md)：从最终 DTB 核实 GPU OPP 与热管理默认值（仅主机）。
