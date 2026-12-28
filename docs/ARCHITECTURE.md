# 架构契约

本文只定义跨层契约。目录细节见[仓库布局](architecture/repository-layout.md)，引导链见[启动架构](architecture/boot-architecture.md)，来源见[来源锁](architecture/source-locks.md)。

| 层 | 位置 | 职责 |
| --- | --- | --- |
| 平台 | `platforms/qualcomm/sm8250` | Linux Stable 选源、SoC 补丁栈与打包工具 |
| 设备 | `devices/xiaomi/umi` | [共享板级硬件描述](../devices/xiaomi/umi/hardware/README.md)、DTS、ABL 输入锁和预检；过渡期保留内核适配、服务与 rootfs overlay |
| 引导 | `boot` | U-Boot ARM64 EFI 固件与 Android Boot v2 打包器；`chains/` 记录实际交接状态 |
| 发行版 | `distributions/fnos` | 锁定 ISO 用户态、rootfs 与 initramfs 组装、Recovery 安装策略和 OTA 集成 |
| 主机入口 | `tools` | 构建、选源、验证；`tools/device` 仅供明确授权的手动操作 |

## 契约

1. 依赖方向：发行版消费平台与设备的产物。顶层选择 fnOS 兼容栈并交给原生 CSOT 构建，实验构建不加载该栈。平台不依赖发行版，构建内核不挂载或解包发行版 rootfs。
2. 产物交接：内核、DTB、模块以包交付，并带源码 SHA、Linux SHA、profile 与包 SHA-256。
3. ABL → Android Boot v2 → [Umi U-Boot EFI](architecture/umi-uboot-boot.md) 是固件开发路径。U-Boot 只消费设备和引导层输入。ABL 直接加载 Linux 的冻结路径供复现。
4. 全量镜像构建包含原厂 DTBO 与 DTB 的预检。设备刷写按用户指定的项目镜像和分区直接执行，无需重复预检。ROM、XBL、ABL 不由本仓库构建。
5. 发行版自带包、服务、磁盘布局与审计清单，选择已测的引导链，不拥有固件策略。
6. 构建、验证与 CI 只读主机输入，不连接或写入设备。
7. 内核、发行版用户态与 OTA 的结果分开记录。
8. 新板、新发行版或新引导器先写自己的元数据、实现和测试，再写“支持”。
9. 导入的第三方源码快照保持原样；设备适配源码记录基线、改动和逐文件许可。
10. U-Boot 保留标准 UEFI 加载能力，并提供独立 Recovery 启动入口。Recovery 以 Linux 和 initramfs 在内存运行，负责只读 ISO 校验、系统部署与恢复。常规安装仅写指定系统分区，保留 GPT、其他 LUN 和数据卷。首次分区与数据迁移单独处理。详见 [Recovery 设计](architecture/umi-recovery.md)。

## 开发语言

| 用途 | 规则 |
| --- | --- |
| Linux 驱动、U-Boot、UEFI、原生硬件接口 | 默认 C，遵守所属上游的编码、构建及接口约定；汇编仅限架构接口所需。 |
| 主机构建编排、镜像与配置处理、审计发布、测试 | 默认 Python 3.11+，优先标准库和可测试模块；复用同职责实现。 |
| Shell | 用于环境准备、兼容入口和调用系统工具；复杂解析、结构化数据与策略放入 Python。最小启动环境只能用 Shell 时，保留运行约束并补回归。 |
| Go、PowerShell | Go 保留给不依赖完整 rootfs 的 ABL RAM Recovery；PowerShell 仅用于 Windows 专用操作入口。 |

用 DTS、Kconfig、YAML、JSON 等现有声明式格式表达配置；Dockerfile 只描述容器构建环境。不为统一语言重写既有组件或上游快照。新增语言、运行时或独立工具链须先用 ADR 说明必要性、目标环境、依赖及验证计划，经维护者审查后采用。源码规模规则见 [QUALITY](QUALITY.md)。
