# Umi UEFI 固件 DMA 接口核查

日期：2026-12-24

范围：锁定的 Umi 固件源码和 QRTR 复测所用的固件卷，主机静态核查。

核对 Umi 固件源 `48bc41218c480519bfd299c22205f44e418df9d0`、Mu Basecore
`cfb93724a06ff86ff5ba971413368a7809ee42a5` 及其余锁定子模块。检查生成的
`umiLinux` DSC、FDF、构建日志及固件卷文件清单。对应 FD SHA-256 为
`653ea16d5a228e50d8a7f67d67c956d752d278bf51232ca5f746fe7edd290b83`。
原始记录见 [QRTR 复测](../../xiaomi-umi/evidence/uefi-survey-v2-20261224-qrtr.md)。

| 候选 | 核查结果 |
| --- | --- |
| `IoMmuLib` | 生成的库声明引用 Mu 实现。该库查找 `EDKII_IOMMU_PROTOCOL`，映射调用依赖协议提供方。固件卷中的 SMMU 相关条目只有本项目的只读调查驱动，未发现适用的 IOMMU 提供方。 [Mu 源码](https://github.com/microsoft/mu_basecore/blob/cfb93724a06ff86ff5ba971413368a7809ee42a5/MdeModulePkg/Library/IoMmuLib/IoMmuLib.c) |
| Mu `SmmuDxe` | 实现面向 SMMUv3，本轮 Umi 调查对象为 MMU-500。 [Mu 驱动声明](https://github.com/microsoft/mu_basecore/blob/cfb93724a06ff86ff5ba971413368a7809ee42a5/ArmPkg/Drivers/SmmuDxe/SmmuDxe.inf) |
| 厂商 HALIOMMU | 上游 Umi 在显示设备 attach 后无法从 DisplayDxe 返回，随后从该实验的启动列表移除 HALIOMMU。该记录只覆盖显示 bring-up，未建立 UFS DMA 映射契约。 [锁定的上游记录](https://github.com/reAAAq/uefi-umi/blob/48bc41218c480519bfd299c22205f44e418df9d0/Platforms/Xiaomi/umiPkg/README.md) |

WP-12 进入真机 GPT 实验前，需有适用于 Umi UFS 两个 SID 的平台映射提供方，
或平台明确保留、静止且无陈旧转换的上下文库。映射提供方需明确共同缓冲区、单次
传输、解除映射以及停止 DMA 后交还控制器的行为。真机非安全视图只覆盖当时可读
的流匹配表，独占归属仍待平台资料证明。

随后依次验证物理 UFS 主 GPT 头、停止 DMA 与路由恢复、RAM FAT 的 Linux EFI
交接，再做唯一物理 ESP 启动。持久安装和 GRUB 另行验收。
