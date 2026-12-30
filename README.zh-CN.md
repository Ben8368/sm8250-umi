# SM8250-UMI

面向 **小米 10（Umi）/ 高通骁龙 865（SM8250）** 的U-Boot 固件项目。独立于小米、高通和 fnOS。[English](README.md)

[固件迁移计划](docs/implementation-plan.md#固件迁移)包括启动和安装 fnOS 官方 ARM64 ISO。 <!-- fact: fnos-official-iso=planned -->

## 能力矩阵

| 子系统 | 已验证（限实测构建） | 已实现待验证 | 实验性 | 不支持或已退役 |
| --- | --- | --- | --- | --- |
| 引导 | ABL / Android Boot v2 <!-- fact: abl-linux-boot=verified-scoped --> | — | U-Boot Btrfs/EFI <!-- fact: uboot-native=experimental --> | — |
| 内核与系统 | 原生 fnOS ARM64 Btrfs（ISO 用户态） <!-- fact: fnos-native-image=verified-scoped --> | Linux 6.18.y 构建（冻结）、UFS AH8 / MGLRU / 调度优化 | Linux 7.3.y（冻结）、fnOS 官方内核与 Umi 驱动、fnOS OTA¹ | 独立 Debian/Ubuntu <!-- fact: debian-ubuntu=unsupported -->（早期 Debian 移植已退役） |
| 显示与媒体 | CSOT 90 Hz、Adreno 650 Turnip、Iris H.264 | ST FTS 触摸、内置扬声器与麦克风 | Qualcomm VA-API、Venus | SMS 面板；CSOT 60 Hz 已退役 |
| 接口与网络 | USB NCM/ACM | USB Host 切换、QCA6390 Wi-Fi/蓝牙、SDX55M LTE/NR | NFC | 摄像头、指纹、红外 |
| 电源 | 基础充电与固定 USB PD | 电量上限、有线 PPS | 无线充电 | 休眠与深度待机 |
| NAS 服务 | Samba 守护进程 | WebDAV/FTPS | Docker | — |

¹ 全新 fnOS 1.2.1011/c1193 经 WebUI 更新到 1.2.1202/c1275，首次自动重启确认新槽。非空 ZFS 卷仅由临时服务挂载时，首轮更新亦自动确认 c1275；原生登记卷的自动切换待验证。

[证据与验证边界](docs/xiaomi-umi/capabilities.md) · [项目上下文](docs/CONTEXT.md)

本仓库尚无公开 Release。<!-- fact: release-current-repo=none --> [发布与刷写指南](docs/xiaomi-umi/release.md)

[U-Boot 构建](boot/loaders/u-boot/README.md#构建) · [过渡 Linux 构建](docs/xiaomi-umi/build.md) · [文档索引](docs/README.md) · [贡献](CONTRIBUTING.md) · [许可与出处](NOTICE.md)
