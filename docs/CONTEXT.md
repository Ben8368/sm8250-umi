# 当前上下文

核对日期：2026-12-10

本文只维护全局阶段与近期优先级；其余事实见 [GOVERNANCE](GOVERNANCE.md) 指向的权威位置。

## 阶段

独立仓库，维护路径与实验路径见 [ARCHITECTURE](ARCHITECTURE.md)，发布状态见[发布](xiaomi-umi/release.md)。

## 状态摘要

内核、fnOS、OTA 与 UEFI 的验证范围见[能力表](xiaomi-umi/capabilities.md)。

## 近期优先级

1. [WP-09/WP-10](implementation-plan.md)：`d64d056` 已全量刷写并启动；SSH home、WebDAV TLS 身份及手动服务稳定性通过限定 L3。fnOS WebUI 激活、认证文件访问、FTPS 与配置存储后的 Docker 仍待验；PR #18 当前源码 CI 全绿。
2. [WP-03](implementation-plan.md)：从最终 DTB 核实 GPU OPP 与热管理默认值（仅主机）。
3. [WP-04](implementation-plan.md)：补全 UEFI 保留区核对，再分阶段验证 Linux EFI Stub 与 `ExitBootServices()`。
