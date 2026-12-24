# Umi UFS DMA 接管与上下文库归属复核

日期：2026-12-24
范围：WP-12；锁定固件卷、已有 DXE 原始采集、Xiaomi 公开 Android 源码与外部 Umi 实验。

真机 GPT 状态为 **BLOCKED**。同机型的外部 XNU 实验为最后一个上下文库提供了候选依据，仍缺本项目 ABL → EDK2 阶段的独占分配和交还依据。适用于两条 UFS 流的固件映射接口也尚未确认。本轮仅进行主机复核。前次 [固件接口核查](2026-12-24-umi-uefi-dma.md) 的原始结论和证据保留。

## 本机观测与同机型对照

- 重新回放 [Umi DXE 原始 ramoops](../../xiaomi-umi/evidence/uefi-survey-v2-20261224-qrtr.md)，v2.1、v2.2 均通过 CRC。`ID0=0x4c017e57` 给出 87 个 stream-match 槽，`ID1=0x6000004a` 给出 74 个上下文库（0–73）。`CR0=0x00270406` 的 `USFCFG` 置位。唯一可见匹配项 `slot=4` 指向上下文库 4，其掩码不命中 `0xe0` 或 `0x4e0`。记录覆盖非安全全局表，未采集全局 `ID2` 或库 73 的 `SCTLR`、`CBAR`、`CBA2R`。项目 Linux 7.3.10 设备树也将两条 UFS 流接到同一个 `apps_smmu`。 [7.3.10 寄存器字段](https://github.com/gregkh/linux/blob/ea5adf2e9e933a41805de530979d773340ee0cc0/drivers/iommu/arm/arm-smmu/arm-smmu.h#L29-L71) · [UFS 节点](https://github.com/gregkh/linux/blob/ea5adf2e9e933a41805de530979d773340ee0cc0/arch/arm64/boot/dts/qcom/sm8250.dtsi#L2516-L2530)
- `reAAAq/UniXNU-umi` 报告一台 12 GiB/256 GB Umi 的 UFS 根卷启动成功。该 XNU 驱动在接管时自行选取 `NUMCB - 1`，检查已有流的冲突与库的启用状态，核对实际 DMA 分配和地址能力，配置两条 UFS 流，再开始 I/O。其主机夹具使用与本次 DXE 样本相同的 `ID0`、`ID1` 和显示流条目，另设 `ID2` 与库状态，因而可以在夹具中选到库 73。公开真机摘要没有提供本项目固件阶段的交接记录。该实现将队列和映射留给同一个 XNU 内核使用，公开接管代码未给出临时固件映射卸载和恢复初值的完整流程。 [外部真机摘要](https://github.com/reAAAq/UniXNU-umi/blob/3eb72578597d2ca16471b172d45eddc096a34a04/README.md) · [接管代码](https://github.com/reAAAq/UniXNU-umi/blob/3eb72578597d2ca16471b172d45eddc096a34a04/package/UmiSmmuTakeover.h) · [主机夹具](https://github.com/reAAAq/UniXNU-umi/blob/3eb72578597d2ca16471b172d45eddc096a34a04/package/ufs-tests/UmiSmmuTakeover.cpp) · [XNU 主机驱动](https://github.com/reAAAq/UniXNU-umi/blob/3eb72578597d2ca16471b172d45eddc096a34a04/package/UmiNativeUfsHost.inc)
- Linux 的 Qualcomm 驱动在探测到旁路写入被替换时，将最后一库登记到自己的 `context_map`。这个登记发生在 Linux 管理 SMMU 时。项目已归档的 [真机旁路写入失败](../../xiaomi-umi/evidence/uefi-ufs-device-20261223.md) 与该类故障一致。库 73 因此有理由作为核查对象，现有 DXE 数据只提供可见流引用的信息。 [Linux Qualcomm SMMU 探测](https://github.com/gregkh/linux/blob/ea5adf2e9e933a41805de530979d773340ee0cc0/drivers/iommu/arm/arm-smmu/arm-smmu-qcom.c#L481-L520)

## 映射接口核查

| 候选 | 实际找到的接口或证据 | Umi EDK2 缺口 |
| --- | --- | --- |
| MiCode `umi-q-oss` | Kona 的 `apps_smmu` 声明 `qcom,skip-init`。下游驱动读取已有有效的翻译流并在 Linux 的分配位图中保留其上下文。安全页表后端的 SCM 映射/解除映射调用接收已有的 secure device ID 和 context bank 编号。 [设备树](https://github.com/MiCode/kernel_devicetree/blob/2aa073826fa357cc672c1e0f590d9dbe904203b0/qcom/msm-arm-smmu-kona.dtsi#L71-L81) · [Linux 交接代码](https://github.com/MiCode/Xiaomi_Kernel_OpenSource/blob/db67ca6001320efc1f945c270635434fc403a9d4/drivers/iommu/arm-smmu.c#L4206-L4300) · [SCM 后端](https://github.com/MiCode/Xiaomi_Kernel_OpenSource/blob/db67ca6001320efc1f945c270635434fc403a9d4/drivers/iommu/io-pgtable-msm-secure.c) | 核对的嵌入式 UFS 节点及 Umi 覆盖未声明给 EFI 的上下文库或适用的安全域配置。SCM 后端的存在未建立当前固件可调用的 UFS 服务。 [UFS 节点](https://github.com/MiCode/kernel_devicetree/blob/2aa073826fa357cc672c1e0f590d9dbe904203b0/qcom/kona.dtsi#L3048-L3093) · [Umi 覆盖](https://github.com/MiCode/kernel_devicetree/blob/2aa073826fa357cc672c1e0f590d9dbe904203b0/qcom/umi-sm8250.dtsi#L5-L12) |
| Mu `EDKII_IOMMU_PROTOCOL` | 核对 Mu `IoMmuLib` 的协议查找及现有 GPT 探针的未压缩 `FVMAIN.Fv`，该卷未见标准协议 GUID 字面值。这是静态交叉检查。已有的编译清单也未接入适用的提供方。 [Mu 代码](https://github.com/microsoft/mu_basecore/blob/cfb93724a06ff86ff5ba971413368a7809ee42a5/MdeModulePkg/Library/IoMmuLib/IoMmuLib.c) · [GPT 探针构建](../../xiaomi-umi/evidence/uefi-ufs-gpt-ram-20261224.md) | 需要实现 Umi 双 SID 映射并可在该固件中使用的提供方。 |
| 厂商 `HALIOMMUDxe` 与 `UFSDxe` | 同 SoC 的 Pad 6 `pipa` 固件将它们共同编入 DXE。锁定的 Binaries 子模块含 `pipa` 条目，其来源标注 `OS2.0.12.0.UMZMIXM`；两份驱动均未见标准 EDK II 协议 GUID 字面值。Umi 上游的厂商显示实验曾在 HALIOMMU attach 路径后停滞。 [Pad 6 DXE 清单](https://github.com/Project-Silicium/Mu-Silicium/blob/96d84defd36bc14748b9d5655cdb9aa9ac7e8035/Platforms/Xiaomi/pipaPkg/Include/DXE.inc#L50-L59) · [Umi bring-up](https://github.com/reAAAq/uefi-umi/blob/48bc41218c480519bfd299c22205f44e418df9d0/Platforms/Xiaomi/umiPkg/README.md) | 子模块的锁定树中无 `umi/` 条目。Pad 6 的驱动组合未建立面向 Umi 的 ABI、映射生命周期或独占分配。 |

## GPT 放行条件

仍需来自 Umi 平台的证据，表明固件可为两个 SID 建立、解除 DMA 映射，或表明具体上下文库在整个实验期间交给本 EFI 驱动独占。若采用上下文库方案，还需核对同次启动的控制寄存器、路由和 DMA 地址能力，落实旧队列停止、两条流配置读回、DMA 结束后恢复原状态和失败回滚。当前 C 适配器对保留库检查流引用和 `SCTLR`，会保存及恢复 `CBAR`，尚未覆盖对照实现中的 `ID2` 地址宽度和 `CBA2R` 检查。有关联的主机修订应在取得归属依据后绑定实际映射方式。然后按 [WP-12](../../implementation-plan.md) 顺序验证物理 GPT、停 DMA 与恢复路由和 RAM EFI 交接。

用 GCC 13.3.0 和 ASan/UBSan 复跑外部 XNU 的纯主机夹具，退出码为 0。
覆盖两条流的分配、冲突拒绝、写入拒绝和地址位宽，属于外部源码的合成回归。
本机 `out/uefi-ufs-dma-audit-20261224/` 保留来源账本及离线检查输出。
下载的源码以提交和 Git blob 校验，逐文件记录 SHA-256。`sources.tsv` 摘要为
`081ce699d2df56f4dab12891b40ec8ec1175c3f7ce7545f130b86330406510a6`，
`local-audit.tsv` 摘要为 `c043958e842e641f32f48ccb1bb7804ba3eb81f992f6117c8e9af5939b94e2e9`。
