# 产品范围

## 身份与目标

SM8250-UMI 是小米 10（Umi）/ 高通骁龙 865（SM8250）的社区 U-Boot 固件项目。长期维护范围包括 Umi 板级初始化、设备树、Android Boot v2 封装、ARM64 UEFI 引导和恢复。

## MVP

CSOT 面板设备通过独立 Recovery 从 fnOS 官方 ARM64 ISO 安装到内置 UFS 的指定系统分区，保留厂商分区与用户数据，随后启动 fnOS 并验证官方更新。U-Boot 继续提供标准 ARM64 UEFI 启动能力，使用官方 fnOS 和另一套 Linux 介质验证。实际状态见[能力表](xiaomi-umi/capabilities.md)。

Recovery 消费 ISO 中的系统归档并部署必要的 Umi 启动适配。常规重装复用已存在的系统分区，保留 GPT 和其他 LUN。首次布局初始化及数据迁移单独验收。迁移期间保留冻结构建与过渡路径的复现入口，见[实施计划](implementation-plan.md#固件迁移)。

Recovery 使用[单独构建的精简 Linux 7.3.y](architecture/umi-recovery.md#自动构建-73y)，可在未安装 fnOS 时运行。

## 非目标

- 为 fnOS 系统维护自建 Linux 内核系列，以及新增 EDK2 固件或独立 Debian/Ubuntu 定制发行版。
- 构建、替换 ROM、XBL 或 ABL，或分发 fnOS 专有用户态、厂商固件和 donor 镜像。
- 新增其他 SoC、机型、SMS 面板支持或 Windows/ACPI 平台兼容性。
