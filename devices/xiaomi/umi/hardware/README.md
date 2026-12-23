# Xiaomi Umi 板级硬件描述

[memory-map.json](memory-map.json) 维护原生和 generic CSOT Linux 与实验性 EDK2 共同使用的内存事实。固定区记录物理起点和长度，FastRPC 记录动态池的大小、对齐和允许窗口。FastRPC 的窗口末端为开区间，真机上的分配地址由 Linux 决定。

| 项目 | 依据 |
| --- | --- |
| ramoops 固定区与 console/pmsg 布局 | [Linux donor DTS](../kernel/dts-donor.dts)、锁定 EDK2 的 Umi 串口库与[温重启回放](../../../../boot/loaders/edk2/usb-replay.md) |
| DFPS 固定区 | [锁定的显示设备树快照](../../../../docs/architecture/source-locks.md)、[真机 EFI 内存图](../../../../docs/xiaomi-umi/evidence/uefi-linux-73-20261223/device.md) |
| FastRPC 动态池 | [Linux donor DTS](../kernel/dts-donor.dts)、[真机 EFI 内存图及 Linux CMA 结果](../../../../docs/xiaomi-umi/evidence/uefi-runtime-reset-20261223/device.md) |

Linux 构建在 ABL 符号隔离完成后读取打包用 DTB。EDK2 配置生成读取同一份描述，核对锁定配置的内存表和 ramoops 串口库，并生成 FDT 诊断和引导应用共用的头文件。生成清单记录描述、脚本与输出的 SHA-256。

```bash
python3 -B devices/xiaomi/umi/hardware/memory_map.py "$FINAL_LINUX_DTB"
python3 -B boot/loaders/edk2/test-fdt-reservations.py "$PREPARED_EDK2_SOURCE" --wrapper-dtb "$FINAL_LINUX_DTB"
```

第二条命令编译生成的 EDK2 内存表并调用生产 FDT 扫描器。静态 wrapper DTB 的 RAM 占位符会在临时副本中填入历史真机 RAM banks。实际 ABL 修改、EFI 内存图及 Linux 分配结果由对应真机证据记录。其余保留区继续由现有 EFI 扫描器检查。

## U-Boot 接口预留

未来 Umi 移植使用锁定基线中的 SoC DTS/DTSI 和标准 Devicetree bindings。板级硬件事实在本层维护，运行时 DRAM banks 从经验证的上一级交接或板级探测取得。Umi 专属的 U-Boot 初始化配置放在设备引导层的板级 `*-u-boot.dtsi`，重定位、镜像装载和 LMB 保留策略由 U-Boot 引导层负责。参见 [U-Boot Devicetree Control](https://docs.u-boot.org/en/stable/develop/devicetree/control.html#adding-tweaks-for-u-boot) 和 [Logical Memory Blocks](https://docs.u-boot.org/en/stable/develop/lmb.html)。

U-Boot 的 control FDT 用于固件自身的 Driver Model。共享层的输入是实际传给 Linux 的 working FDT，应在 overlay 和 fixup 完成后取样。固定的 ramoops、DFPS 区间须在移植时核对 LMB 与装载地址。FastRPC 继续以 `size`、`alignment` 和 `alloc-ranges` 交给 Linux 分配。参见 [U-Boot FDT 命令](https://docs.u-boot.org/en/stable/usage/cmd/fdt.html) 和 [Devicetree 规范](https://devicetree-specification.readthedocs.io/en/latest/chapter3-devicenodes.html#reserved-memory-node)。

```bash
python3 -B devices/xiaomi/umi/hardware/memory_map.py "$FINAL_LINUX_DTB" "$UBOOT_WORKING_DTB"
```

命令逐个校验两份 DTB 中本层维护的保留区字段，允许 DRAM banks、引导参数和其他无关节点不同。运行时 LMB、重定位和 Linux 内核接管按[引导链契约](../../../../docs/architecture/boot-architecture.md#future-handoffs-planned)另行验收。
