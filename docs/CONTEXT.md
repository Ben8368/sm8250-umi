# 当前上下文

核对日期：2026-12-20

本文只维护全局阶段与近期优先级；其余事实见 [GOVERNANCE](GOVERNANCE.md) 指向的权威位置。

## 阶段

独立仓库，维护路径与实验路径见 [ARCHITECTURE](ARCHITECTURE.md)，发布状态见[发布](xiaomi-umi/release.md)。

## 状态摘要

内核、fnOS、OTA 与 UEFI 的验证范围见[能力表](xiaomi-umi/capabilities.md)。

## 近期优先级

1. [WP-11](implementation-plan.md)：7.3.y 原生 TRIM 栈已省略 Umi 的可选硬件扩展并通过增量构建，继续 fnOS 镜像、存储与真机回归，见[精简记录](xiaomi-umi/evidence/kernel-7.3-fnos-simplified-20261220/README.md)。
2. [WP-09/WP-10](implementation-plan.md)：`d64d056` 已全量刷写；SSH home 与 WebDAV 运行/端口通过限定 L3。WebUI 开启后报错但刷新显示已开启，确切报错原因待查；认证文件访问、FTPS 和配置存储后的 Docker 未验。
3. [WP-03](implementation-plan.md)：从最终 DTB 核实 GPU OPP 与热管理默认值（仅主机）。
