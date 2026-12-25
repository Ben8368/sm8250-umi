# Umi U-Boot V6 Btrfs 只读验收

2026-12-25，Xiaomi Mi 10 CSOT。用户授权临时启动。通过 Fastboot 启动
V6 RAM 镜像，经 USB ACM 执行诊断命令，最后用 `reset` 恢复原生 fnOS。
未刷写分区。原生启动摘要确认 7.3.10 内核、Btrfs 与相关服务恢复。

## 实测结果

- UFS 初始化完成，RX/TX Gear 3、双通道，枚举 6 个 LUN。参考时钟标称
  19.2 MHz，主机与设备属性编码均为 0，未测量物理波形。
- 主盘第 34 项为 userdata。`fstype scsi 0:22` 返回 btrfs，
  `btrsubvol` 列出根 ID 5 及两个子卷。根目录、`/etc` 和模块目录均可列出。
- 下表的 U-Boot CRC32 与本地 2026-12-21 原生 rootfs 镜像离线恢复后
  使用 Python zlib 计算的值一致。未登录设备计算在线文件摘要。

| 路径 | 字节 | CRC32 |
| --- | ---: | --- |
| `/etc/debian_version` | 6 | `cde47488` |
| `/lib/modules/7.3.10-csot-sm8250/modules.dep` | 51209 | `8629da14` |
| `/lib/modules/7.3.10-csot-sm8250/modules.alias` | 350556 | `dfaf4261` |
| `/var/lib/dpkg/status` | 1137807 | `baa4f12e` |

首次计算 status 的命令缺少右花括号，串口进入续行。补结束输入后，
重新执行 CRC32 获得上表结果。只读恢复的参考文件中模块路径位于
`/usr/lib/modules`，与设备上的 `/lib/modules` 路径对应。

## 输入与边界

原始日志和镜像保存在本机 `out/umi-uboot-v6-20261225/`，公开记录省略设备标识。
构建使用锁定 U-Boot 源码、项目 donor 和 SHA-256 为
`ddeb27e95d213d4739178447b8bc33668add42988cef554de9f2b5da8dbddefd`
的 DTBO。全表预检和镜像回读通过。恢复后的原生启动摘要报告的 DTBO
摘要为 `70840bc4ecc8b76158d746610ccbe812ee425fa27d5abf1b13d623a7949461f6`。
本次没有对该已安装 DTBO 重新执行离线全表预检。

| 文件 | SHA-256 |
| --- | --- |
| `umi-serial.img` | `642fc48fe2f61837a0f1cfa206d0768406c61eeb505b892847c9a389f379514a` |
| `umi.config.resolved` | `d1655ec31d8aa04d233661880bc0e8e24f8ba63dd44eb6873f1687af50d2bac8` |
| `SHA256SUMS` | `7e07e96368cccef55ef3bf0c672a99aa19d9db32c521c3c484a58ff17bcfc0ae` |
| `serial.log` | `70ab83751cc0dc405e47abf750dab547bdb2de6058485a63b889ba146d984aba` |
| `fastboot.log` | `c3ed173a8e37b0089b3125ed72a965f90d949c19812d0de76de8e793bc2bb8f2` |
| `native-serial.log` | `8e1019df245410e84ee1d1cffb8fff35765df64f134f8d51067a285bdf457b6f` |

本轮未确认所读文件的压缩 extent 类型，未验证内核交接、持久启动或 OTA。

```umi-evidence
level: L3
claim: Umi CSOT 的 V6 探针读取 Btrfs 目录与四个文件，CRC32 匹配离线参考
result: PASS
date: 2026-12-25
environment: Windows Fastboot、USB ACM、Xiaomi Mi 10 实机
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-uboot-serial
source_sha: 6cc98380f0aa61a8e13d383ffd0939cca30771df
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: umi-csot-usb-acm V6
toolchain: GCC 13.3.0、GNU ld 2.42
config: umi.config.resolved SHA-256 d1655ec31d8aa04d233661880bc0e8e24f8ba63dd44eb6873f1687af50d2bac8
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 用户本轮明确要求 U-Boot 上机验收并确认 Fastboot 已连接
artifact_sha256: 642fc48fe2f61837a0f1cfa206d0768406c61eeb505b892847c9a389f379514a
commands: fastboot boot、ufs init、scsi scan、part list、fstype、btrsubvol、ls、load、crc32、reset
exit: NOT APPLICABLE: 串口无独立退出码，依据命令输出及离线 CRC32 比对判定，Fastboot 返回 0
scope: 目录和文件读取通过，原生系统恢复；离线参考匹配
not_covered: 在线文件摘要、压缩 extent 类型、内核交接、持久启动、OTA
```
