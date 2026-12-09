# 当前上下文

核对日期：2026-12-09

本文只维护全局阶段与近期优先级；其余事实见 [GOVERNANCE](GOVERNANCE.md) 指向的权威位置。

## 阶段

独立仓库，维护路径与实验路径见 [ARCHITECTURE](ARCHITECTURE.md)，发布状态见[发布](xiaomi-umi/release.md)。

## 状态摘要

内核、fnOS、OTA 与 UEFI 的验证范围见[能力表](xiaomi-umi/capabilities.md)。

## 近期优先级

1. [WP-10](implementation-plan.md)：修复 UEFI ISO 用户态首启 SSH/TLS 问题，重新构建完整私有镜像，并用 SSH 验证存储配置后的 Docker daemon/API；物料完成并预检前不得请求用户进入 Fastboot。RAM 启动不算验收。
2. [WP-02](implementation-plan.md)：WebDAV/FTP TLS 修复的指定真机端到端验收。
3. [WP-03](implementation-plan.md)：从最终 DTB 核实 GPU OPP 与热管理默认值（仅主机）。
