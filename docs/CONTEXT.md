# 当前上下文

核对日期：2026-12-29

## 阶段

项目维护 Umi U-Boot ARM64 UEFI 固件，内置 UFS 安装转向独立 Recovery。Recovery 复用既有 7.3.y Linux 适配；已测边界见[能力表](xiaomi-umi/capabilities.md)。

## 近期优先级

1. 为 [M5](implementation-plan.md#固件迁移)补做授权后的物理掉电恢复、跨重装存储发现与多用户权限验收。
2. [M3/M7](implementation-plan.md#固件迁移)：保留标准 UEFI，继续验证真机 USB Host、GRUB、GOP 和外置介质启动。
3. [过渡 OTA](implementation-plan.md#过渡路径与历史工作包)：补原生登记卷的第二组内核更新、看门狗接管后挂起、冷启动与断电恢复。
