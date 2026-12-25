# Umi 官方内核双槽与 EFI 交接前回退

2026-12-25，Windows 上的 WSL Ubuntu 24.04。仅操作本地主机副本。
基线与分支见下，使用未提交工作区。构建日志、工具版本、双槽归档、
设备专属 DTB 与模块留在本地 `out/umi-fallback-d80276f/`。
`changes.sha256` 覆盖本轮引导源码、环境、测试与发布器，清单 SHA-256 为
`40bff1994835ed824bd03fa39f9431764fde0c1c83773c24795636c6d62df9c3`。
最终 U-Boot 构建清单 `uboot-inputs.sha256` 的 SHA-256 为
`98f53165925dfb34c7912c003e01dadd21ecb6d6afb6a1196e2dec8a9ea7edbc`。

## 构建与离线发布

按 [c1193 构建指南](../build.md#c1193) 从锁定的 trimfs 提取装机内核。
官方内核源码提交未知，下方 Linux 提交只对应[外置驱动源码](../../../devices/xiaomi/umi/kernel/sm8250-bsp.lock)。
官方 GCC 12.2.0，外置驱动 GCC 13.3.0。gcc-sm8250、pinctrl-sm8250、sm8250
分别核对 14、4、6 项符号 CRC，vermagic 与官方 UFS 模块一致。
缺少 vmlinux，未生成外置驱动 BTF。保留官方解压 Image，定制 initramfs 未加探针计时器。
`audit.json` 的 SHA-256 为 `153f56efb7a3e52f688cd173df7dbf81a70cbbcfdcd644fba56887093d8b81fa`。

| 文件 | SHA-256 |
| --- | --- |
| c1193 Image | `e3c4b739f94456c490e819f77d0a3c3991851b60a11e70a6e2a89aee16a7a173` |
| c1193 initramfs | `312846c3c2c127f430d00bc8e910cade80941bd60a94f91f4c3ace83c0899b47` |
| c1193 模块归档 | `139cfe180991b17dc57a51609612f10bbc6a6af65afd3fe459a8237916e54b15` |
| 两槽运行时 DTB | `7c9894c6a11ad41c7cbb7506f327485087c624f2bf9e90e34a1a542299e7754d` |
| current.bin，c1193 | `9f0c11054f9ffc6764de5304a72f9801fee4bc0354d6f78cb8ef589cc8d634c6` |
| previous.bin，[7.3.10 参考槽](uboot-efi-slots-20261225.md) | `18c5838ac66fd0dbe8956645665fb7869d2637a5039b01923f5ddaac332169ac` |
| 双槽归档 | `65a2a2d51750951041bfa7bbd427fc4c864f0d088a29cfde1e6bd786449504e4` |

两次独立输出目录构建的 U-Boot Boot 镜像逐字节一致。通过 12 项 DTBO 预检、
只读配置与命令检查、Android v2 解包回读。离线发布后按三个文件重算两份清单，
并用 tar 比对归档与暂存目录。Boot 镜像只含引导器及板级 DTB，启动文件和模块另存。

```umi-evidence
level: L2
claim: Umi efi-slots 固件构建和官方 c1193 外置驱动、双槽离线组装
result: PASS
date: 2026-12-25
environment: WSL Ubuntu 24.04 x86_64，Python 3.12.3，QEMU binfmt
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-fnos-efi-slots
source_sha: d80276f2339cb2f59894beae952d5d620a419dbe
linux_sha: 3318f10fa28986dc5767444de585e00369c4ace3
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-slots，CSOT，c1193 current 与 7.3.10 previous，工作区清单见上
toolchain: aarch64-linux-gnu-gcc 13.3.0，GNU ld 2.42
config: umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
artifact_sha256: 582d6262da2a387063a551baccf43a0b33a96ce708a4594f235f7a18220a4bc3
commands: build-umi-official.py、official-kernel-audit.py --root、build.sh efi-slots、publish-slot.py 的 publish 和 record、cmp、tar --compare
exit: 0
scope: 锁定装机归档、驱动构建与 ABI 检查、Boot 镜像和离线双槽
not_covered: 真机、根卷安装、网络服务、OTA 更新内核及安装器
```

## sandbox 故障测试

按[复测说明](../../../boot/loaders/u-boot/README.md#efi-slots)执行。
首次 sandbox 默认构建因主机缺少 swig 停止，改用 NO_PYTHON=1，
关闭 EFI_RUNTIME_UPDATE_CAPSULE、EFI_CAPSULE_ON_DISK 与 TOOLS_MKEFICAPSULE，
单独构建 u-boot 和 u-boot.dtb。sandbox 使用 512 MiB RAM，配置 SHA-256 为
`8e3f4747fa520e341ce055141d045ab5b45bbb7532a0653e0313177869bbecd7`。
主机以 GPT 文件模拟磁盘，使用真实 U-Boot Btrfs、读盘和 SHA-256 命令。
替代 UFS 枚举、ACM 和 bootefi，检查交接次数、目录摘要、initramfs 摘要、地址、长度及根 UUID。

| 测试场景 | 观测 |
| --- | --- |
| 模拟 EFI 成功返回、失败返回 | 只交接 current 一次，随后进入诊断 |
| 手动 current、previous | 各自只交接指定槽 |
| 扫描失败 | 直接进入诊断 |
| current 清单缺失、摘要错误、三个文件各自等长损坏、initramfs 长度变化 | 只交接 previous 一次 |
| 根 UUID 不符、两个槽各坏一个文件、两个清单均缺失、重复 userdata | 两槽均不交接，进入诊断 |

```umi-evidence
level: L1
claim: 合成槽与真实双槽各 15 个 U-Boot sandbox 场景
result: PASS
date: 2026-12-25
environment: WSL Ubuntu 24.04，U-Boot sandbox，sgdisk 1.0.10，btrfs-progs 6.6.3
source_sha: d80276f2339cb2f59894beae952d5d620a419dbe
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
artifact_sha256: 613b82cb159c40fb7e8def428a115887da0c0fcae5d5343e2c2e3abe8ced99e3
commands: test-efi-slots.py 默认夹具及 --slots 传入 c1193 与 7.3.10
exit: 0
scope: 工作区清单见上，覆盖只读选槽、损坏拒绝和模拟 EFI 边界
not_covered: 真机 UFS 性能、执行 EFI、内核启动、用户态健康确认、断电及跨重启回滚
```

## 网络待验

复查[前次第四轮 RAM 记录](uboot-efi-slots-20261225.md)对应的系统日志。
umiusb0-ovs 在 41.68 秒激活。umiusb0 在 27.44 秒发起 DHCP，73.02 秒无租约并重试，
86.98 秒 wait-online 超时。本轮未改 NetworkManager 策略，仍需在真机区分物理口与桥接口的配置。
