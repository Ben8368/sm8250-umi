# 架构契约

本文只定义跨层契约。目录细节见[仓库布局](architecture/repository-layout.md)，引导链见[启动架构](architecture/boot-architecture.md)，来源见[来源锁](architecture/source-locks.md)。

| 层 | 位置 | 职责 |
| --- | --- | --- |
| 平台 | `platforms/qualcomm/sm8250` | Linux Stable 选源、SoC 补丁栈、导入的源码快照、打包工具 |
| 设备 | `devices/xiaomi/umi` | 板级元数据、DTS、CSOT 暂存、服务、rootfs overlay、ABL 预检、EDK2 硬件覆盖 |
| 引导 | `boot` | Android Boot v2 打包器；实验性 EDK2 构建与诊断；`chains/` 记录实际交接状态 |
| 发行版 | `distributions/fnos` | 官方底包审计、rootfs 与 initramfs 组装、OTA 集成 |
| 主机入口 | `tools` | 构建、选源、验证；`tools/device` 仅供明确授权的手动操作 |

## 契约

1. 依赖方向：发行版消费平台与设备的产物；平台不依赖发行版；构建内核不挂载或解包发行版 rootfs。
2. 产物交接：内核、DTB、模块以包交付，并带源码 SHA、Linux SHA、profile 与包 SHA-256。
3. 引导路径互不替代：ABL → Android Boot v2 → Linux 为维护路径；EDK2 诊断为实验路径。EFI 诊断应用成功不等于 Linux EFI 交接。
4. 设备使用前必须通过匹配的原厂 DTBO 预检；ROM、XBL、ABL 不由本仓库构建。
5. 发行版自带包、服务、磁盘布局与审计清单，选择已测的引导链，不拥有固件策略。
6. 构建、验证与 CI 只读主机输入，不连接或写入设备。
7. 内核、发行版用户态与 OTA 的结果分开记录。
8. 新板、新发行版或新引导器先写自己的元数据、实现和测试，再写“支持”。
9. 导入的源码快照保持原样，Umi 选择快照的方式在设备层。
