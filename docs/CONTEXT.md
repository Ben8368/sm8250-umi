# 当前上下文

核对日期：2026-12-28

## 阶段

项目维护 Umi U-Boot ARM64 UEFI 固件，内置 UFS 安装转向独立 Recovery。Recovery 复用既有 7.3.y Linux 适配；已测边界见[能力表](xiaomi-umi/capabilities.md)。

## 近期优先级

1. [M4–M5](implementation-plan.md#固件迁移)：实现 Recovery 的 ISO 暂存、布局检查、独立启动与受限安装，验收数据保留。
2. [M3/M7](implementation-plan.md#固件迁移)：保留标准 UEFI，继续验证真机 USB Host、GRUB、GOP 和外置介质启动。
3. [过渡 OTA](implementation-plan.md#过渡路径与历史工作包)：补带卷首轮自动切换、冷启动与断电恢复。
