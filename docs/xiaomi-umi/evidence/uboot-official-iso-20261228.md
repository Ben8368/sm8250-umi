# U-Boot 独立构建与官方 fnOS ISO 复核

日期：2026-12-28。范围：离线主机构建、只读 ISO 检查及 QEMU ARM64。真机启动、安装和 OTA 均待验。

## Umi 固件

用锁定的 U-Boot `904d52b8cc8ae5e7983fc2a328a1fde200702c93` 和相同 ABL donor/DTBO，分别从归档前提交 `c0ec217` 与拆分后的固件子树构建。后者只带 U-Boot、Android Boot v2 打包器、板级 DTS 与 ABL 工具和基线。工具链为 GCC 13.3.0、DTC 1.7.0，配置和完整输入摘要留在本地构建清单。

| Profile | 验证结果 |
| --- | --- |
| `efi-trial` | 两次构建的 Boot 镜像与 DTB 逐字节一致。Boot SHA-256 为 `0f18705be9fdce0794e9434fefef1e6e0bd5e51833c78fd04e108da318311b7f`。 |
| `efi-media` | 从独立子树编译、DTBO 全表预检和产物摘要校验通过。Boot SHA-256 为 `9c35f66928d45a0f191d2d57c2aaf24b981452e82251b54a499f284e6d8c4ae8`。 |

## 官方 ISO 内核勘误

复核 [旧静态审计](../uefi/official-arm-iso-audit.md) 的同一份官方 1.2.1011 ISO。ISO 长 3,201,017,856 字节，SHA-256 为 `11b5fb1948e3bcf35944cf447badaad01f589038ad652b8d230c74904fe8d31b`。

- 原始 GRUB 的图形与救援菜单都读取 `install.a64/vmlinuz`。解包该文件的 gzip 得到 ARM64 EFI Stub，内核版本为 `6.18.18.c920-trim`。原图形与救援 initramfs 也都使用此版本。旧审计的 6.12.57 来自包盘点，官方 EFI 菜单实际启动 c920。
- 实际安装器内核的嵌入配置启用 EFI Stub、USB 存储与 Qualcomm DWC3。两套 initramfs 均含匹配的 UFS QCOM、QMP UFS PHY、SM8250 GCC 与 pinctrl 模块。模块可用性仍须在 Umi 的设备树与实际硬件上核对。
- ISO 按原样作为 USB 块介质时包含 MBR 类型 `0xef` 的 EFI 分区。GRUB 随后以介质标识读取 ISO 中的内核与 initramfs。

## QEMU 结果

QEMU 8.2.2 `virt`、Cortex-A72，以同一上游提交的 `qemu_arm64_defconfig` 构建 U-Boot。模拟 USB EHCI 以只读方式接入未修改的 ISO。固件成功从 USB 运行 GRUB 并启动默认图形项；串口记录 `Start TRIM installer`，Xorg 报告当前内核为 c920。

`bochs-display` 上 Xorg 返回 `no screens found`。PCI VGA 上 Xorg 启动后未出现可用界面。另接空白 64 GiB 虚拟目标盘复测，2 GiB 内存配置进入原版内核但未显示界面，4 GiB 配置遇到模拟 EHCI 枚举超时。没有执行安装。原 ISO 在试验后复核 SHA-256 一致。

实测覆盖 EFI → GRUB → 原版 c920 与 initramfs 的交接。Umi 的 GOP、USB Host、物理 ESP 及系统安装须按[真机验收](../../device-acceptance.md#official-arm64-media)验证。

原始串口、构建日志、配置及摘要存于本地归档 `uboot-transition-20261228`。
