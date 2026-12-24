# 当前上下文

核对日期：2026-12-24

本文只维护全局阶段与近期优先级；其余事实见 [GOVERNANCE](GOVERNANCE.md) 指向的权威位置。

## 阶段

独立仓库，维护路径与实验路径见 [ARCHITECTURE](ARCHITECTURE.md)，发布状态见[发布](xiaomi-umi/release.md)。

## 状态摘要

内核、fnOS、OTA 与 UEFI 的验证范围见[能力表](xiaomi-umi/capabilities.md)。

## 近期优先级

1. [WP-04/WP-12](implementation-plan.md)：[MEMRSV 实机样本](xiaomi-umi/evidence/uefi-memrsv-20261224.md)已校验；[DMA 归属复核](archive/research/2026-12-24-umi-ufs-dma-ownership.md)后已完成[恢复加固与 bank 73 真机 GPT 探针](xiaomi-umi/evidence/uefi-ufs-bank73-20261224.md)，真机 GPT 与 EFI 启动已验；物理 ESP、持久安装与平台独占待验。
2. [WP-09/WP-10](implementation-plan.md)：WebDAV 首次开启等待与默认传输问题已完成设备运行时修复和单击复验，见[已知问题](known-issues.md)。新镜像冷启动、认证文件访问、FTPS 和配置存储后的 Docker 仍待验证。
3. [WP-03](implementation-plan.md)：从最终 DTB 核实 GPU OPP 与热管理默认值（仅主机）。
