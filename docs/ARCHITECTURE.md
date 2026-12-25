# 架构契约

本文只定义跨层契约。目录细节见[仓库布局](architecture/repository-layout.md)，引导链见[启动架构](architecture/boot-architecture.md)，来源见[来源锁](architecture/source-locks.md)。

| 层 | 位置 | 职责 |
| --- | --- | --- |
| 平台 | `platforms/qualcomm/sm8250` | Linux Stable 选源、SoC 补丁栈、导入的源码快照、打包工具 |
| 设备 | `devices/xiaomi/umi` | [共享板级硬件描述](../devices/xiaomi/umi/hardware/README.md)、DTS、按子系统暂存内核适配、服务、rootfs overlay、ABL 预检、EDK2 硬件覆盖 |
| 引导 | `boot` | Android Boot v2 打包器；实验性 EDK2 构建与诊断；`chains/` 记录实际交接状态 |
| 发行版 | `distributions/fnos` | 锁定 UEFI ISO 用户态、rootfs 与 initramfs 组装、OTA 集成 |
| 主机入口 | `tools` | 构建、选源、验证；`tools/device` 仅供明确授权的手动操作 |

## 契约

1. 依赖方向：发行版消费平台与设备的产物。顶层选择 fnOS 兼容栈并交给原生 CSOT 构建，实验构建不加载该栈。平台不依赖发行版，构建内核不挂载或解包发行版 rootfs。
2. 产物交接：内核、DTB、模块以包交付，并带源码 SHA、Linux SHA、profile 与包 SHA-256。
3. ABL → Android Boot v2 → Linux 为维护路径。EDK2 和 [Umi U-Boot EFI](architecture/umi-uboot-boot.md) 为实验路径，各自记录启动与设备验收范围。
4. 全量镜像构建包含原厂 DTBO 与 DTB 的预检。设备刷写按用户指定的项目镜像和分区直接执行，无需重复预检。ROM、XBL、ABL 不由本仓库构建。
5. 发行版自带包、服务、磁盘布局与审计清单，选择已测的引导链，不拥有固件策略。
6. 构建、验证与 CI 只读主机输入，不连接或写入设备。
7. 内核、发行版用户态与 OTA 的结果分开记录。
8. 新板、新发行版或新引导器先写自己的元数据、实现和测试，再写“支持”。
9. 导入的第三方源码快照保持原样；设备适配源码记录基线、改动和逐文件许可。

## 开发语言

| 用途 | 规则 |
| --- | --- |
| Linux 内核、驱动、UEFI/EDK2、原生硬件接口 | 默认 C，遵守所属上游的编码、构建及接口约定；汇编仅限架构接口所需。 |
| 主机构建编排、镜像与配置处理、审计发布、测试 | 默认 Python 3.11+，优先标准库和可测试模块；复用同职责实现。 |
| Shell | 用于环境准备、兼容入口和调用系统工具；复杂解析、结构化数据与策略放入 Python。最小启动环境只能用 Shell 时，保留运行约束并补回归。 |
| Go、PowerShell | Go 保留给不依赖完整 rootfs 的 ABL RAM Recovery；PowerShell 仅用于 Windows 专用操作入口。 |

用 DTS、Kconfig、YAML、JSON 等现有声明式格式表达配置；Dockerfile 只描述容器构建环境。不为统一语言重写既有组件或上游快照。新增语言、运行时或独立工具链须先用 ADR 说明必要性、目标环境、依赖及验证计划，经维护者审查后采用。源码规模规则见 [QUALITY](QUALITY.md)。
