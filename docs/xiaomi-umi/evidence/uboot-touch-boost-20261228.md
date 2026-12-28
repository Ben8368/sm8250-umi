# Umi 横屏菜单触控复测

日期：2026-12-28。范围：小米 10 CSOT 的 U-Boot 菜单触控，使用 Fastboot 临时启动镜像。

[前一轮诊断](uboot-touch-correction-20261228.md)在启用升压供电时报 `boost-supply (-19)`。本轮镜像为 PM8150B GPIO 补上驱动匹配，现场确认触控已响应。

用户先报拖动仍触发扫描，随后明确更正为「拖动不触发扫描」「点击才触发」。按最终现场反馈，手指点按并松开 `Boot USB EFI` 会触发扫描。从同一项按住拖到菜单上方空白处再松开，留在菜单且没有触发扫描。横屏方向、前摄避让和实体键沿用[前一版的独立观察](uboot-touch-correction-20261228.md)，本记录的 PASS 只覆盖触控。

外部归档 `uboot-touch-boost-20261228` 保留镜像、配置、构建输入和主机测试日志。`fastboot-ram-20261228-195303-596.log` 记录临时启动命令退出码为 0。项目源码为以下基线加归档 `firmware-source-inputs.tar.gz`，其 SHA-256 为 `f9db13075646635875f3e7aa6df51e0c619aac096df9f5445b589f860524daab`。

```umi-evidence
level: L3
claim: efi-touch 菜单通过点按触发 USB EFI 扫描，拖出选项后松手取消
result: PASS
date: 2026-12-28
environment: Windows Fastboot 临时启动与用户现场观察
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uboot-firmware-transition
source_sha: c0ec217b7afb00d131a772dd7b8e353ecb2f2e67
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-touch
toolchain: GCC 13.3.0、DTC 1.7.0
config: umi.config.resolved SHA-256 9bbe6ee2f1eb3e762d9dc21f1c397196f1f66f2f3b5c472339e52d56a2e420b3
device: Xiaomi Mi 10 (umi)
variant: CSOT / ST FTS521
authorization: 用户要求本轮 Fastboot 上机验收
artifact_sha256: 7ed1869025b42349ad1fe341482291a5ae6026edb44e8edea1c7a244f86444eb
commands: fastboot boot umi-touch-landscape.img
exit: NOT APPLICABLE: 菜单行为以现场点按和拖动观察判定，无独立退出码
scope: 无安装 U 盘时，点按 USB EFI 项触发扫描，拖到上方空白后松手取消
not_covered: OTG 枚举、外置介质读取、GRUB、fnOS 安装器输入、持久刷写
```
