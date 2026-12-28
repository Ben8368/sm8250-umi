# Umi 横屏触控验收更正

日期：2026-12-28。范围：横屏版触控真机结果。

用户更正[上次观察](uboot-touch-landscape-20261228.md#usb-c-口朝左的修正版)：横屏版触摸无响应，菜单只显示 `Use Vol +/- and Power`。原记录中的 USB EFI 点按和拖动取消 PASS 作废，扫描提示仅确认由电源键触发。USB-C 口朝左的画面方向、前摄无文字遮挡、音量加减导航及电源确认照原观察记录。

```umi-evidence
level: L3
claim: USB-C 口朝左修正版的启动菜单触控
result: FAIL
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
authorization: 用户要求本轮 Fastboot 上机验收
artifact_sha256: 4ed5de9540a0b729d8d0dc287cc404cda7abf1cbd3c40a5521e14f65ccb263f8
commands: fastboot boot umi-touch-landscape.img
exit: NOT APPLICABLE: 以触摸时画面的现场观察判定
scope: 触摸无响应，仅显示实体键提示
not_covered: USB 安装介质、安装器触控
```

## 总线诊断与修正候选

- 诊断镜像 `0fc53db4647c8984d278324eb8c4f6c4431c0568dcb463fa36fe2308740b7672` 的屏上状态为 `Touch unavailable: I2C bus probe (-6)`。Fastboot 日志保存在外部归档 `uboot-touch-diagnose-20261228`，文件名 `fastboot-ram-20261228-194027-539.log`。
- GPIO I²C 修正候选改用 GPIO36/37 驱动触控总线。Linux 仍可匹配 GENI compatible 与原默认引脚状态。镜像 `3fe2d84c056d82ef8bf4759035993297e2e1dbef0debbde4e7d2c4c49ef2fbd9` 已通过 ARM64 构建、12 项 DTBO 预检、装配读回和主机点按测试，归档为 `uboot-touch-gpio-20261228`。
- GPIO I²C 候选上机后报告 `Touch unavailable: boost-supply (-19)`，已进入触控驱动的供电阶段。Fastboot 日志为 `fastboot-ram-20261228-194637-919.log`。最终 DTB 显示升压使能连接 PM8150B GPIO5，其 provider compatible 为 `qcom,pm8150b-gpio`，当时的 U-Boot GPIO 匹配表缺少此型号。
