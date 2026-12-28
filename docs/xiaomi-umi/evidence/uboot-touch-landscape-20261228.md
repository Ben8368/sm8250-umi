# Umi U-Boot 横屏触控与按键

日期：2026-12-28。范围：CSOT 小米 10 启动菜单、横屏构建、实体键和无介质时的 USB EFI 路径。

## 竖屏版首次真机

[首次构建记录](uboot-touch-20261228.md)对应的镜像经 `fastboot boot` 临时启动，Fastboot 退出码为 0。日志保存在外部归档 `uboot-touch-20261228` 的 `fastboot-ram-20261228-191530-882.log`。

- 现场确认菜单正常显示，方向为竖屏。点按 `Boot USB EFI` 后显示 `No EFI boot entry found`。
- 音量减移动高亮，音量加无响应。短按电源键后画面刷新，未单独确认执行了哪项。
- 现场暂无安装 U 盘，OTG 枚举、读盘、GRUB 和安装器均为 NOT RUN。

```umi-evidence
level: L3
claim: 竖屏 efi-touch 菜单显示、触控触发 USB EFI 扫描和音量减导航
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
config: 归档 uboot-touch-20261228 中的源码快照、构建摘要及 umi.config.resolved
device: Xiaomi Mi 10 (umi)
variant: CSOT / ST FTS521
authorization: 本轮用户接入 Fastboot 并要求上机验收
artifact_sha256: 412fb376dbad6d5af7fc8423f66d6609025605e95c9e2c3e2a1f53a05742a665
commands: fastboot boot umi-touch.img
exit: 0
scope: 用户目视确认菜单可见、点按 USB EFI 触发无启动项提示、音量减移动高亮
not_covered: 音量加实测失败，电源确认未定，横屏、USB 安装介质和持久刷写不在本次实测范围
```

## 横屏版

菜单随 ABL 帧缓冲旋转 90 度，USB-C 口朝右。命中检测根据视频控制台方向转换 FTS521 的原始坐标。PM8150 GPIO 输入保留设备树配置的偏置和电源选择，音量加所在的 GPIO6 使用上拉。

- ARM64 构建、12 项 DTBO 预检、Boot v2 段读回及最终 DTB 检查通过。最终 DTB SHA-256 为 `57fe54411a2b43a9fb96f0e305d9aa0e516f19a20df4cc2f23a4d6921761acea`。
- 主机测试覆盖四种旋转方向、三个选项的边界、选项间隔、抬手、拖动、越界、多指和取消事件。
- 构建输入、已解析配置、测试脚本和日志保存在外部归档 `uboot-touch-landscape-20261228`。

```umi-evidence
level: L2
claim: 横屏 efi-touch ARM64 构建与 Boot v2 装配
result: PASS
date: 2026-12-28
environment: WSL Ubuntu 24.04
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uboot-firmware-transition
source_sha: c0ec217b7afb00d131a772dd7b8e353ecb2f2e67
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-touch
toolchain: GCC 13.3.0、DTC 1.7.0
config: umi.config.resolved SHA-256 388671f3cdecd054c367774ac5e9952c7b9a98185228a33fe294ecdc4dd1a520
artifact_sha256: 507c5cc2754a270a3cab44310a6e6deabe9e0fc0838aae4f8393ce44e3376541
commands: bash boot/loaders/u-boot/build.sh u-boot.tar.gz boot-donor.img dtbo.img NEW_OUTPUT_DIR efi-touch
exit: 0
scope: 主题分支基线加归档源码快照 1ec1cdfa4047d883f3c0b1ef11f8f8e0c9feb1167b3c336b6729f547c82fd219。包含已编译旋转驱动、最终 DTB 按键配置和装配读回
not_covered: 真机横屏、触摸、电源确认、音量加减和 USB 安装介质
```

横屏版经 `fastboot boot umi-touch-landscape.img` 临时启动，主机退出码为 0。日志为横屏归档中的 `fastboot-ram-20261228-192634-134.log`。现场确认画面已横屏，方向与目标相反，需要旋转 180 度以避开前摄开孔。此版点按与实体键未重测。

## USB-C 口朝左的修正版

按现场反馈调整为逆时针 90 度，逻辑坐标到面板坐标的变换与原屏上诊断日志一致。菜单与 U-Boot 日志共用视频控制台，前摄位于文字起始端的另一侧。四种旋转方向的点按主机测试重跑通过。

- 输入、产物与日志保存在外部归档 `uboot-touch-landscape-left-20261228`。
- 最终 DTB SHA-256 为 `541fbe2a6836292972d4b05d1db1a166ae2cf03f2c92cc730fbb8b0458b8fbf0`。已验证旋转属性、触控 GPIO 与按键配置。

```umi-evidence
level: L2
claim: USB-C 口朝左的 efi-touch ARM64 构建与 Boot v2 装配
result: PASS
date: 2026-12-28
environment: WSL Ubuntu 24.04
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uboot-firmware-transition
source_sha: c0ec217b7afb00d131a772dd7b8e353ecb2f2e67
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-touch
toolchain: GCC 13.3.0、DTC 1.7.0
config: umi.config.resolved SHA-256 388671f3cdecd054c367774ac5e9952c7b9a98185228a33fe294ecdc4dd1a520
artifact_sha256: 4ed5de9540a0b729d8d0dc287cc404cda7abf1cbd3c40a5521e14f65ccb263f8
commands: bash boot/loaders/u-boot/build.sh u-boot.tar.gz boot-donor.img dtbo.img NEW_OUTPUT_DIR efi-touch
exit: 0
scope: 主题分支基线加归档源码快照 6c19391511efafe9614a4a820ba9caf85c02fdcaed355663eb33626729bd8b40。包含最终 DTB 检查、12 项 DTBO 预检和装配读回
not_covered: 真机画面与输入、USB 安装介质
```

修正版经 `fastboot boot umi-touch-landscape.img` 临时启动，主机退出码为 0。日志为修正版归档中的 `fastboot-ram-20261228-193109-008.log`。

现场确认 USB-C 口朝左时菜单与日志同向，前摄开孔未遮挡文字。触屏点按 `Boot USB EFI` 后显示 `No EFI boot entry found`。从该项拖至菜单上方空白处再抬手，留在菜单且未触发扫描。音量加减均可移动高亮，短按电源确认后显示扫描日志，最后再次提示找不到 EFI 启动项。

```umi-evidence
level: L3
claim: USB-C 口朝左修正版的显示、USB EFI 点按、拖动取消、音量加减和电源确认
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
config: umi.config.resolved SHA-256 388671f3cdecd054c367774ac5e9952c7b9a98185228a33fe294ecdc4dd1a520
device: Xiaomi Mi 10 (umi)
variant: CSOT / ST FTS521
authorization: 本轮用户接入 Fastboot 并要求上机验收
artifact_sha256: 4ed5de9540a0b729d8d0dc287cc404cda7abf1cbd3c40a5521e14f65ccb263f8
commands: fastboot boot umi-touch-landscape.img
exit: 0
scope: 用户目视确认菜单和日志同向且前摄无文字遮挡，点按触发 USB EFI 扫描，拖至空白处再松手取消，两枚音量键均改变高亮，电源键触发扫描并返回无启动项
not_covered: 实体安装介质的 OTG 枚举与读盘、GRUB、安装器输入、持久刷写
```
