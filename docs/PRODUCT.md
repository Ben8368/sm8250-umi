# 产品范围

## 身份与目标

SM8250-UMI 是小米 10（Umi）/ 高通骁龙 865（SM8250）的社区 U-Boot 固件项目。长期维护范围包括 Umi 板级初始化、设备树、Android Boot v2 封装、ARM64 UEFI 引导和恢复。

## MVP

CSOT 面板设备使用 U-Boot 启动未经修改的 fnOS 官方 ARM64 安装介质，安装到外置独立磁盘，移除介质后从 ESP 启动，并走官方更新。用另一套标准 ARM64 Linux 介质核对通用启动契约。实际状态见[能力表](xiaomi-umi/capabilities.md)。

UFS 安装取决于安装器能否使用既有分区并保全厂商 GPT 和其他 LUN。迁移期间，冻结的自建 Linux 及现有 fnOS 构建保留复现入口，官方内核过渡 BSP、initramfs 和 OTA 适配随原生路径逐项验收退出。见[实施计划](implementation-plan.md#固件迁移)。

## 非目标

- 新增自建 Linux 内核版本、EDK2 固件或独立 Debian/Ubuntu 定制发行版。
- 构建、替换 ROM、XBL 或 ABL，或分发 fnOS 专有用户态、厂商固件和 donor 镜像。
- 新增其他 SoC、机型、SMS 面板支持或 Windows/ACPI 平台兼容性。
