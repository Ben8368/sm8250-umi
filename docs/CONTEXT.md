# 当前上下文

核对日期：2026-12-07

本文只维护全局阶段与近期优先级；其余事实见 [GOVERNANCE](GOVERNANCE.md) 指向的权威位置。

## 阶段

独立仓库，`main` 已含 PR #1（Linux Stable 6.18.67 内核构建恢复）与 PR #2（EDK2 QEMU 回归）。本仓库尚无 Tag 或 Release。

## 状态摘要

- 内核：构建自动选最高正式 6.18.y。6.18.67 `csot-90` 已有 Actions L2 记录，无同版真机验收。
- fnOS 与 OTA：真机记录来自历史构建，新构建未验证。
- UEFI：实验性诊断，Linux EFI Stub 与 `ExitBootServices()` 未验证。
- 能力边界见[能力表](xiaomi-umi/capabilities.md)，证据口径见 [QUALITY](QUALITY.md)。

## 近期优先级

1. [WP-01](implementation-plan.md)：授权后对 6.18.67 `csot-90` 包做真机内核验收。
2. [WP-02](implementation-plan.md)：WebDAV/FTP TLS 修复的指定真机端到端验收。
3. [WP-03](implementation-plan.md)：从最终 DTB 核实 GPU OPP 与热管理默认值（仅主机）。
