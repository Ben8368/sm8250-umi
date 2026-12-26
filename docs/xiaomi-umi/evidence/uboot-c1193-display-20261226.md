日期：2026-12-26
范围：Umi CSOT 的 c1193 显示/GPU/USB/充电节点/PON 修复与持久 U-Boot Boot 启动及回退

# Umi 官方 c1193 显示、USB 与持久 U-Boot 验收

2026-12-26（主机 UTC+08:00）。基线 `6156d73391c8863115b313cd9f4c8e0bf501b74a` 加本轮未提交工作区；
改动文件摘要：`panel-xiaomi-umi-csot.c` `218d1083…0f0efa`、`build-umi-official.py`
`bae44719…4d0d406`、`official_c1193_bsp.py` `ef3ebd9a…78628a`、
`umi_official_compat.py` `4d8bdbcb…e78273`、`sm8250-bsp.lock` `c61dcdf5…ecdf2`。
设备为 Xiaomi Mi 10 Umi（CSOT），经 USB NCM/ACM 与 SSH 操作，本轮授权真机调试、启动和刷写。
原始日志、槽归档、恢复镜像与私钥材料仅留在本机 `out/umi-uboot-c1193-20261226/`。

## 起始状态核对与恢复

接入时设备运行原生 `7.3.10-csot-sm8250`（非 EFI），`boot` 分区摘要
`f6becd4546da5b18e883eb015dab046319f440fe94999822d8a1d32f532904d3`。检查发现上一轮
`/var/tmp/umi-c1193-acceptance-bsp-1225/` 的 `restore.sh` 未执行：`restored` 文件不存在，
`original-modules/` 仍在备份目录，设备 `/usr/lib/modules/6.18.18.c1193-trim` 为 3750 个候选文件
（13 个 `extra/*.ko`），`.umi-boot/current.bin` 仍指向 c1193 BSP 候选槽 `cf9c64f0…`，
网络目录仍含 c1193 overlay 与 `50-umi-timeout.conf`。

随后按备份恢复：模块目录换回 3740 个原始文件并通过 `original-modules.sha256`；恢复原始
NetworkManager link/conf、服务单元与网络脚本、原始 `current.bin`（`18c5838a…`，7.3.10 参考槽）
和 `previous.bin`（`23a26da3…`）；移除 `50-umi-timeout.conf` 和 `pending.bin`。保留 12 月 26 日
原生 USB 修复写入的 `umi-usb-setup` 物理口 `method=disabled`，避免重新引入重复地址。
备份原件仍保存在设备 `/var/tmp/umi-c1193-acceptance-bsp-1225/`。

## 显示与 GPU 修复

参考运行时 DTB 的摘要为 `7c9894c6a11ad41c7cbb7506f327485087c624f2bf9e90e34a1a542299e7754d`。
给根节点 `compatible` 追加 `qcom,sm8250` 后为 `7caa16579dc35af8557c19c8bb41c0d3f5ebcc7c42cfd6ebb9cf95a2d90fa837`，
使 `ubwc_config` 找到 SM8250 表，解决此前 `msm-mdss` 的 `-22` 探测失败。

从设备原生 RootFS `/usr/lib/firmware` 取以下文件放入 c1193 initramfs，避免
`adreno_load_gpu` 与 GMU 初始化失败：

| 文件 | SHA-256 |
| --- | --- |
| `qcom/a650_sqe.fw` | `c863ceac3a823af215205d7803776bfdc68098c2c2a5d2fd05b4aa77cd336b4b` |
| `qcom/a650_gmu.bin` | `df79fa8482fcc7587bb239b9c9e2b24bce4729893b990fe3f82b30da8175b01c` |
| `qcom/sm8250/a650_zap.mbn` | `5f513fd08f40dc22a419bc3b06a8a450e963ae4d103a72d60dd32eee35b29cd3` |

（`out/linux-builder-20261218/firmware.tar` 中的通用 ZAP 摘要为已拒绝的 `0624d84e…`，未使用。）

对官方 c1193 `msm.ko` 追加 `FBINFO_VIRTFB`：原文件
`b8908e99d5f957c192a0aac5962a0bf76c24bf286398e588fcc4e1298598e184` 经
`umi_official_compat.py` 的固定分支补丁后为
`6b0dbb489f5602a9472edd8f5b62879cbd5cb6cd8ee377e3e69417c70f9e8510`。补丁只把
`drm_fb_helper_fill_info` 调用替换为等价调用后设置 `fbi->flags |= FBINFO_VIRTFB`，不再出现
`fb0: sys_imageblit/fillrect: framebuffer is not in virtual address space`，GPU 加载
`a650_sqe.fw`、`a650_gmu.bin` 与 GMU v2.1.8。

另按锁定的 Linux 6.18.18 `drivers/regulator/qcom-refgen-regulator.c` 构建
`qcom-refgen-regulator.ko`（`a22fba8335ea99cc1d2b60d0a9c1cd8de3eb7c1ef098262a025f9c0bcc218125`），
在 `msm` 前加载；`refgen` 由 `ae94000.dsi` 消费，不再使用 dummy regulator。该模块已纳入
`official_c1193_bsp.py` 与 `sm8250-bsp.lock`，`build-umi-official.py` 同时支持可选
`--firmware-archive/--firmware-sha256` 注入上述三份固件。

**黑屏根因与面板修复。** 启动时 U-Boot logo 后在 simpledrm 阶段短暂花屏，随后 msm 接管即黑屏。
面板诊断读取首次 prepare 的 `GET_POWER_MODE (0x0a)` 为 `0x08`/`0x0c`，不是正常显示状态；
手动对 `/sys/class/graphics/fb0/blank` 执行 1→0（第二次 panel prepare，unprepare 后 reset 被拉低）
读取为 `0x9c` 且屏幕恢复。将 `umi_csot_prepare()` 的 ACTIVE_LOW reset 低电平脉宽从 1–2 ms
改为 200 ms、释放后等待 50 ms 后，首次 prepare 即正常进入显示状态，开机自动显示控制台，
无需用户态 blank/chvt。20 ms/50 ms 中间值与仅增加 DCS 读取多轮复测均不稳定，最终采用
200 ms/50 ms 且移除诊断读取的干净模块
`4750469e76ae31b49132a3bf14d13288f9b5905adc8a5c261781ec329618b25e`。

```umi-evidence
level: L3
claim: 官方 c1193 在 Umi 上经 U-Boot EFI 槽启动后自动点亮 CSOT 面板并加载 GPU 固件
result: PASS
date: 2026-12-26
environment: Xiaomi Umi CSOT，U-Boot EFI 2.11，fnOS 根卷，SSH 与串口/现场面板观察
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-uboot-c1193-ota
source_sha: 6156d73391c8863115b313cd9f4c8e0bf501b74a
linux_sha: 3318f10fa28986dc5767444de585e00369c4ace3
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-slots 工作区构建，c1193 v15，无诊断面板驱动
toolchain: U-Boot GCC 13.3.0、GNU ld 2.42；外置/面板模块 GCC 13.3.0；官方内核 GCC 12.2.0
config: U-Boot umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 2026-12-26 本轮对话中的用户真机调试、启动与刷写授权
artifact_sha256: 1685537363dbe933f672810dce0f34b79913372a3e0bf3f5b988babec3c7e80a
commands: fastboot boot/flash boot、publish-slot.py、dmesg、journalctl、现场观察
exit: 0
scope: v15 槽（slot 2283569c…）首次 panel prepare 自动显示；EFI=yes；a650_sqe/gmu 与 GMU v2.1.8 加载；refgen 已消费；SSH/WebUI/七个服务可用
not_covered: 其他面板或内核版本、自动回滚、持久 EFI 变量、安装器与 OTA
```

当前 v15 槽 `boot.json`：Image `e3c4b739…a173`、initramfs
`b71292f32903143207b6f331946ccc663bd53d28ddcb07e5cf6525d57d534f02`、DTB
`7caa1657…a837`；槽目录 `2283569ced081cdaa9f2bb86d116ef3851f5f54bb4fced05b7d1ee4f0223b167`，
`current.bin` `16855373…7c80a`。

## c1193 USB、服务、充电与 PON

持久 U-Boot 启动 c1193 后，`efi=yes`；USB NCM/ACM 枚举（主机 `172.16.42.2`），SSH 与
`http://172.16.42.1:5666/login` 返回 200；`ssh`、`trim_init`、`trim_nginx`、`usersrv`、
`umi-usb-network`、`umi-usb-acm`、`docker` 均 active，`NetworkManager-wait-online.service`
在启动约 4.4 s 后 Finished。本次启动 `umiusb0` 为 `umi-usb-setup`（`method=manual`）直接持有
`172.16.42.1/24`，未出现 OVS 重复地址。`pm8150b-charger` 已绑定并报告
`TYPE=USB, ONLINE=1, STATUS=Not charging, VOLTAGE_NOW=4865136, CURRENT_NOW=356505`；
`qcom-battery` 报告容量 81%、`Discharging`。从 c1193 多次执行
`systemctl reboot bootloader` 均进入 ABL Fastboot（`fastboot devices` 可见
已识别的设备，序列号已脱敏），可完成 RAM 启动和分区写入。

```umi-evidence
level: L3
claim: 官方 c1193 v15 持久启动后 USB 管理、fnOS 七项服务、等待单元、充电节点绑定与 PON reboot bootloader 可用
result: PASS
date: 2026-12-26
environment: Xiaomi Umi CSOT，U-Boot EFI 2.11，持久 Boot 分区，USB NCM/ACM，fnOS SSH/WebUI
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-uboot-c1193-ota
source_sha: 6156d73391c8863115b313cd9f4c8e0bf501b74a
linux_sha: 3318f10fa28986dc5767444de585e00369c4ace3
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-slots 工作区构建，c1193 v15 持久启动
toolchain: U-Boot GCC 13.3.0、GNU ld 2.42；面板/外置模块 GCC 13.3.0；官方内核 GCC 12.2.0
config: U-Boot umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 2026-12-26 本轮对话中的用户真机调试、启动与刷写授权
artifact_sha256: 1685537363dbe933f672810dce0f34b79913372a3e0bf3f5b988babec3c7e80a
commands: SSH、systemctl、curl、ip、fastboot devices
exit: 0
scope: 单次持久启动的 USB/服务/等待时序、充电节点绑定读数和 PON 进入 Fastboot；屏幕自动显示
not_covered: 充电电流与保护闭环、PON 重启原因细节、重复 OTA、自动回滚
```

## 持久 U-Boot Boot 与回退

先备份原 Boot 分区 134,217,728 字节（`/dev/sdc50`，摘要 `f6becd45…904d3`；压缩副本保存在
`out/umi-uboot-c1193-20261226/boot-original.img.gz`，SHA-256 `407bb7fd…b318d`）。将
U-Boot `efi-slots` 镜像 `933b037d78a0f586656fd78fad9277d0a4473d8fbff0ab9a5d6e681bd7501f54`
经 `fastboot flash boot` 写入并重启（Fastboot 打印已知的 `fetch:super ... unknown command`，
`Writing 'boot' OKAY`，退出 0）；从 Boot 分区回读前 733,184 字节摘要一致。设备不经过
`fastboot boot` 自动经 U-Boot 进入 c1193 v15（EFI=yes，boot ID `c3ef8ce3…`），屏幕自动正常显示、
七项服务 active、WebUI 200。

回退试验：移走 `current.bin` 后普通重启，U-Boot 判定 current 缺失，自动经 `previous.bin`
（7.3.10 参考槽 `18c5838a…`）启动到 `7.3.10-csot-sm8250`（EFI=yes，boot ID `eafff507…`）。
再恢复 v15 `current.bin` 并重启，自动回到 c1193 v15（EFI=yes，boot ID `934f1bf7…`），
USB/七项服务/WebUI 正常且屏幕自动显示。

```umi-evidence
level: L3
claim: Umi 从刷入 Boot 的 U-Boot 持久启动并经普通重启验证进入 c1193 v15，current 缺失时回退 previous 7.3.10，恢复清单后回到 c1193
result: PASS
date: 2026-12-26
environment: Xiaomi Umi CSOT，ABL Fastboot，Boot 分区 U-Boot efi-slots，USB NCM/ACM，fnOS SSH
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-uboot-c1193-ota
source_sha: 6156d73391c8863115b313cd9f4c8e0bf501b74a
linux_sha: 3318f10fa28986dc5767444de585e00369c4ace3
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-slots 持久 Boot 实验，c1193 v15 current，7.3.10 previous
toolchain: U-Boot GCC 13.3.0、GNU ld 2.42
config: U-Boot umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 2026-12-26 本轮对话中的用户真机调试、启动与刷写授权
artifact_sha256: 933b037d78a0f586656fd78fad9277d0a4473d8fbff0ab9a5d6e681bd7501f54
commands: fastboot flash boot、fastboot reboot、systemctl reboot、mv/restore current.bin、fastboot devices
exit: 0
scope: Boot 分区写入、普通重启自动进入 c1193、current 缺失回退 previous、恢复 current 回 c1193 及回读前 733184 字节摘要
not_covered: 断电冷启动、内核挂起/用户态失败后跨重启自动回滚、持久 EFI 变量、安装器与 OTA 更新内核
```

## 边界与后续

- 设备当前处于实验状态：Boot 分区为本实验 U-Boot，`/usr/lib/modules/6.18.18.c1193-trim` 为
  含 refgen 与外置驱动的候选树，槽清单 current=v15、previous=7.3.10；未写入 c1193 到 Boot/RootFS 原始分区。
- 原 Boot 备份在主机 `out/umi-uboot-c1193-20261226/boot-original.img.gz`，可在 Fastboot 解压后恢复。
- 尚未实现/验收：启动尝试计数、用户态成功确认、看门狗、kernel hang/用户态失败后的跨重启回滚；
  EFI 变量持久化；设备端 OTA 内核包到槽的提交器与模块重建；安装器；OTA 目标内核 c1275/c1276；
  Iris、摄像头/指纹等外设。

## 复核更正（2026-12-26）

PR #42 复核指出本记录的 L3 `source_sha` 仅指向基线提交，而测试使用的是未提交工作区。
复核确认当时 `build-umi-official.py`、`official_c1193_bsp.py` 与 `sm8250-bsp.lock`
的缩略摘要与提交 `7d462fc` 不一致，原始测试源码快照未保留；已提交构建器还会因
锁定 initrd 含有原始 `msm.ko` 而中止。因此，上文三条 PASS 只能作为绑定已保留槽产物
（`current.bin` 摘要 `1685537363dbe933f672810dce0f34b79913372a3e0bf3f5b988babec3c7e80a`）
的历史真机结果，不能由其 `source_sha` 完整复核源码。后续构建器已修正为校验并替换
initrd 中的原始 `msm.ko`；新真机记录须先保留源码快照与完整输入清单摘要。
