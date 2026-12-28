# Xiaomi Umi 板级硬件描述

[板级 DTS](dts)由 U-Boot 与过渡 Linux 工具共享。[memory-map.json](memory-map.json) 记录 ramoops、DFPS 固定区和 FastRPC 动态池约束，依据 [donor DTS](../kernel/dts-donor.dts)、[锁定快照](../../../../docs/architecture/source-locks.md)及[历史内存交接记录](../../../../docs/archive/README.md#已退役固件)。

## U-Boot 接口预留

Umi 固件构建使用锁定基线中的 SoC DTS/DTSI 和标准 Devicetree bindings。板级硬件事实在本层维护，运行时 DRAM banks 从经验证的上一级交接或板级探测取得。Umi 专属的 U-Boot 初始化配置放在设备引导层的板级 `*-u-boot.dtsi`，重定位、镜像装载和 LMB 保留策略由 U-Boot 引导层负责。参见 [U-Boot Devicetree Control](https://docs.u-boot.org/en/stable/develop/devicetree/control.html#adding-tweaks-for-u-boot) 和 [Logical Memory Blocks](https://docs.u-boot.org/en/stable/develop/lmb.html)。

U-Boot 的 control FDT 用于固件自身的 Driver Model。共享层的输入是实际传给 Linux 的 working FDT，应在 overlay 和 fixup 完成后取样。固定的 ramoops、DFPS 区间须在移植时核对 LMB 与装载地址。FastRPC 继续以 `size`、`alignment` 和 `alloc-ranges` 交给 Linux 分配。参见 [U-Boot FDT 命令](https://docs.u-boot.org/en/stable/usage/cmd/fdt.html) 和 [Devicetree 规范](https://devicetree-specification.readthedocs.io/en/latest/chapter3-devicenodes.html#reserved-memory-node)。

```bash
python3 -B devices/xiaomi/umi/hardware/memory_map.py "$FINAL_LINUX_DTB" "$UBOOT_WORKING_DTB"
```

命令逐个校验两份 DTB 中本层维护的保留区字段，允许 DRAM banks、引导参数和其他无关节点不同。运行时 LMB、重定位和 Linux 内核接管按[引导链契约](../../../../docs/architecture/boot-architecture.md#installer-handoff)另行验收。
