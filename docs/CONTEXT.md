# 当前上下文

核对日期：2026-12-28

## 阶段

项目转向 Umi U-Boot ARM64 UEFI 固件。自建 Linux 冻结；退役固件见[归档](archive/README.md#已退役固件)。已测边界见[能力表](xiaomi-umi/capabilities.md)。

## 近期优先级

1. [固件迁移 M1–M4](implementation-plan.md#固件迁移)：独立构建 U-Boot，验证标准 EFI 介质与官方 fnOS ISO 启动。
2. [固件迁移 M5](implementation-plan.md#固件迁移)：先验证官方安装器对独立外盘的安装与重启，再评估内部 UFS。
3. [过渡 OTA](implementation-plan.md#过渡路径与历史工作包)：补带卷首轮自动切换、冷启动与断电恢复。
