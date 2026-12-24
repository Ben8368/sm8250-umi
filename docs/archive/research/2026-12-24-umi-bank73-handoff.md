# Umi SMMU bank 73 的独占与交还条件

日期：2026-12-24
范围：WP-12，离线回放早期 DXE、GPT 探针和 Linux 阶段的独立记录，核对内核接管顺序及主机模拟。未连接设备或写入 SMMU。

**结论：仍缺平台独占分配和可接受的交还状态。** 默认构建保持上下文库未指定。
复核发现 Linux 记录中有两条非 UFS 流指向 bank 73，模拟固件保留旁路时驱动无法再次接管。
这些记录跨启动、跨阶段，不能拼接为一次连续交还。

## 按阶段复核

| 阶段 | 观测 | 能判定的边界 |
| --- | --- | --- |
| [只读 DXE 调查](../../xiaomi-umi/evidence/uefi-survey-v2-20261224-qrtr.md) | 复跑校验器，v2.1 与 v2.2 CRC 均通过。87 个可见槽只见槽 4 指向 bank 4，两条 UFS SID 均未命中。 | 两份为一次采样的冗余副本。没有采集所有权、不可见路由或整个借用期的变化。 |
| [后续真机 GPT 探针](../../xiaomi-umi/evidence/uefi-ufs-bank73-20261224.md) | 严格恢复版 pstore 第 194–195 行给出 ID1、非零 SCTLR 和零 CBAR；第 216 行通过 GPT。恢复错误行有损字。 | 未取得同一轮接管前、停 DMA 后和 Linux 探测前的完整读回。后续 RAM EFI 启动不能补齐此缺口。 |
| Linux 运行期旧样本 | 应用 SMMU 报告 74 个上下文库。低 32 位显示槽 0、1 的有效 SMR 分别匹配 SID `0x4a0`、`0xc0`，S2CR 均为 `0x49`，即翻译类型、索引 73。槽 2、3 的 UFS SID `0x4e0`、`0xe0` 指向 bank 6。 | 这是 Linux 已配置后的部分表项。槽号、SID、上下文库编号是三个不同字段。路由存在不能证明当时有流量。 |

### 寄存器复算

按 ID1 的 NUMCB、NUMPAGENDXB 和 PAGESIZE 字段，74 个库、每页 4 KiB，
上下文区从第 128 页开始。以应用 SMMU 为基址，bank 73 的 CBAR 偏移为
`0x1124`，CBA2R 为 `0x1924`，SCTLR 为 `0xc9000`。单独按地址采集的
Linux 样本依次读到 `0x10000`、`0`、`0`。

早期批量脚本按 32 位读取，但部分输出有额外的高位 `ffff`，且把 GR1
的 CBAR/CBA2R 起点多加了 `0x100`。其 `idx 73` 行的 CBAR 不能作为 bank 73
证据。此处使用独立地址样本，并用其槽 0 的 32 位读数交叉核对批量路由。基线树将 `0x4a0`
列在已禁用的 MMC 节点，UFS 的两条 SID 另有定义。没有据此判定外设正在传输。

### Linux 何时建立保留

复核[归属审计](2026-12-24-umi-ufs-dma-ownership.md)已有的 Linux Stable
锁定副本，按本地来源账本逐文件复验 SHA-256。SM8250 的应用 SMMU 使用
Qualcomm MMU-500 实现。内核在配置探测时检查 S2CR 行为，命中兼容分支后
将最后一个库登记在 Linux 自己的位图中，禁止其翻译并写入旁路 CBAR。
设备重置随后重新提交路由并禁用未分配的上下文。旁路流可以经翻译型
S2CR 指向该库。这解释了 Linux 样本为何会出现两条引用，也说明不能从
该时刻的寄存器反推 EFI 退出时的状态。具体固件保留仍需平台依据。

## 主机反例与放行条件

[控制器模拟](../../../boot/loaders/edk2/tests/umi-ufs/ControllerTest.c)使用 87 槽、
74 库和非零 SCTLR。默认构建拒绝采用该库；显式测试配置遇到末槽的有效
非 UFS 引用也拒绝。模拟允许恢复时，两个 UFS 路由及原始 CBAR、SCTLR 均复原。
模拟拒绝清零 CBAR 时，释放函数返回成功，但留下 `CBAR=0x10000`、`SCTLR=0`。
此时再次请求被[空闲形态检查](../../../devices/xiaomi/umi/boot/edk2/overlay/UmiUfsDxe/UmiUfsSmmu.h)拒绝。
主机分别以 GCC 和 Clang 执行。测试宏仅用于模拟，未更改设备默认策略。

1. 接管前需要平台确认从 ABL 交接到 DMA 结束期间的独占范围、两条 UFS 路由及其他主控约束，或提供具备映射与解除映射能力的 UFS DMA 接口。无可见引用只用于排除冲突。
2. 退出时须先停止控制器与两条请求列表，再逐项核对临时 SMR、S2CR 和库寄存器。对保留旁路及 FAULT 路由残留索引，需有平台明确接受的终态，或能恢复原值；恢复失败、超时及启动器返回也要覆盖。
3. 取得前述依据后才可对照同次启动的接管前、停机后、Linux 重新配置前三个时间点，排除被 Linux 重置覆盖的差异。现有记录无法证实该时间窗内没有其他使用者。

## 复核来源

本机既有日志的 SHA-256 如下。仅使用旧文件；逐地址样本属于 Linux 运行期，
与早期 GPT 探针中的库初始状态分开解释。

| 文件 | SHA-256 |
| --- | --- |
| DXE 调查 console-ramoops-0 | `3ed5ba5a7e0ef27645844d13cadf4ae02eb6fcf5c0e3c44a1300f2492dbb5ff1` |
| Linux diag-smmu-regs.out | `e398ea6b83c8514ebaab5627989af5f36dcae1578394c6af141daa41fcd34b40` |
| Linux diag-cbar.out | `7e770d15a669e07f71351658e2669b3ab4105b449430f57da9dcbb7a787046fb` |
| 严格恢复版 pstore2.out | `44dcb6e1c8422cbe76fa3db5e05afceb454099c75e495c47fa23ff2944391281` |

- [Linux Qualcomm 探测和旁路路由](https://github.com/gregkh/linux/blob/ea5adf2e9e933a41805de530979d773340ee0cc0/drivers/iommu/arm/arm-smmu/arm-smmu-qcom.c#L451-L580)、[探测与复位次序](https://github.com/gregkh/linux/blob/ea5adf2e9e933a41805de530979d773340ee0cc0/drivers/iommu/arm/arm-smmu/arm-smmu.c#L2189-L2227)、[寄存器定义](https://github.com/gregkh/linux/blob/ea5adf2e9e933a41805de530979d773340ee0cc0/drivers/iommu/arm/arm-smmu/arm-smmu.h)。
- [板级基线](../../../devices/xiaomi/umi/boot/abl/baseline/armbian-baseline-umi-csot.dts)、[UFS 停机](../../../devices/xiaomi/umi/boot/edk2/overlay/UmiUfsDxe/UmiUfsDxe.c)、[路由释放](../../../devices/xiaomi/umi/boot/edk2/overlay/UmiUfsDxe/UmiUfsSmmu.c)、[主机记录](../../xiaomi-umi/evidence/uefi-esp-4kn-20261224.md)。
