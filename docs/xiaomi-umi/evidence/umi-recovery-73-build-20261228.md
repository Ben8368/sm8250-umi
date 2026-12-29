# Umi Recovery 7.3 构建试验

日期：2026-12-28。范围为本地未提交源码的固件编译与内核选源试验。

## U-Boot

基线提交 `6399bbc110728358ab45eae69933a7856c28c852` 叠加工作树修改，
源码归档 SHA-256 为 `74b44841c1f34074adea096fc7ec03437bb5c00df91c5f62b326fd81b8863d3b`。
Debian 12 x86-64 QEMU 虚拟机交叉编译 `efi-recovery`，链接、12 项 DTBO
预检、Boot v2 封装及摘要检查通过。U-Boot 归档 SHA-256 为
`7113571813f7f8cfb9aa923c1845299311f4fcee04816fc1af68331f49d0050d`。

载荷使用本地 7.3.10 镜像生成的只读探针，`recovery.bin` SHA-256 为
`def432992e7254c5eee18e987ec81a7c065cab569020d4a2b87ce1ead2c75dfc`。
固件 `umi-serial.img` SHA-256 为
`91bb69fba2c072a61b52a3f32340473e0762ea74db6396c757b7211779febb9b`。
产物与构建日志位于本地 `out/recovery-uboot-73-20261228/`。
固件未刷写，U-Boot 到 Recovery 的 EFI 交接仍未实测。

## Linux 自动选源

Stable 维护者镜像的在线查询选中 7.3.11，提交为
`5e357b17c0c27529e0b1b9f1cf9abac3050b4d6f`。通过 kernel.org 增量补丁和
上游提交元数据重建后，Git 树与提交摘要均匹配。离线重放使用同一提交。
实际构建发现旧设备树路径失效，已改用 `hardware/dts` 的板级输入。
恢复后平台补丁、Umi 源码暂存、配置和 ABL DTB 校验通过。`namei`、`open`、
Btrfs ioctl、块层、UFS、TCPM 和调度器对象编译通过。完整内核编译在软件模拟
环境中主动中止，Image、模块与 7.3.11 Recovery 打包尚未验证。

本地 `out/recovery-linux-7311-20261228/` 保留配置、源码清单、对象摘要和日志。
修正后的 `build-kernel.sh` SHA-256 为
`eefccfa056f47b282e431aa3fa3cf9e9a37ff8f37b3482abad9f9395ff72e072`，
暂存源码清单 SHA-256 为 `f80e2cb1433408ceb48038bd34bd70acb0a7c0aee2267a1992e43d8bfc370a51`。
7.3.10 的 RAM 启动结果见
[单独记录](umi-recovery-73-ram-20261228.md)。
