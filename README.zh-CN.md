# SM8250-UMI

面向 **小米 10（Umi）/ 高通骁龙 865（SM8250）** 的独立移动 Linux 适配项目。与小米、高通及 fnOS 官方无隶属或背书关系。[English](README.md)

| 范围 | 摘要 |
| --- | --- |
| Linux Stable 6.18.y 与小米 ABL（Android Boot v2） | 仅在限定硬件和历史构建上验证；每个新构建需单独验收 <!-- fact: abl-linux-boot=verified-scoped --> |
| fnOS ARM64（基于 Debian） | 用经核验的官方归档离线组装 Btrfs 原生镜像；据官方 ISO 元数据为 [Debian 13 基础](docs/xiaomi-umi/uefi/official-arm-iso-audit.md)；真机结果限于某个历史构建 <!-- fact: fnos-native-image=verified-scoped --> |
| EDK2 / UEFI | 实验性诊断 <!-- fact: edk2-diagnostics=experimental -->。Umi CSOT 已从 RAM FAT 经 EFI 启动到 Linux 探针 PID 1，仍属实验性，fnOS 经 EFI 启动待测 <!-- fact: uefi-linux-boot=experimental --> |
| U-Boot | 实验性 Umi Btrfs 与 EFI 启动，固定配置写入 Boot 后重启已验证 <!-- fact: uboot-native=experimental --> |
| Debian / Ubuntu | 不单独出镜像：fnOS ARM64 即 Debian 系路径 <!-- fact: debian-ubuntu=unsupported --> |

当前状态、证据等级与边界各有唯一位置：[能力表](docs/xiaomi-umi/capabilities.md)、[项目上下文](docs/CONTEXT.md)、[质量规则](docs/QUALITY.md)。本页不跟踪构建或发布状态。

本仓库尚未发布任何 Release <!-- fact: release-current-repo=none -->。早期仓库的历史 Release 见[发布说明](docs/xiaomi-umi/release.md)。

## 在 Linux 主机上构建

```bash
./tools/device/info.sh
./tools/build/kernel.sh query auto
./tools/build/boot.sh --help
./tools/build/uefi.sh --help
./tools/build/image.sh native --help
```

按[构建指南](docs/xiaomi-umi/build.md)与 [EDK2 指南](boot/loaders/edk2/README.md)准备依赖。构建离线进行，不接触设备。任何硬件操作前阅读[验收策略](docs/device-acceptance.md)；刷写需要明确授权。

[文档索引](docs/README.md) · [架构](docs/ARCHITECTURE.md) · [贡献](CONTRIBUTING.md) · [许可与出处](NOTICE.md)
