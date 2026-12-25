# Umi 真机复验：官方 c1193 与交接前回退

2026-12-25，以 Windows 主机日期为准。设备时钟曾显示 12 月 24 日，
按启动 ID 和单调时间区分会话。用户授权真机验收，使用 USB 本地管理连接。
两次执行 fastboot boot，均未刷写分区、改 GPT、安装 OTA 或修改网络配置文件中的连接策略。
原始日志、暂存包和设备标识留在本地 `out/umi-fallback-d80276f-ram/`。
该目录 SHA256SUMS 的 SHA-256 为
`bda64339700d03d9d41a2addb0fa12cd5c4f08aaae86487fecf3c36fe6de7b04`。

## 输入与准备

使用[本轮构建记录](uboot-efi-fallback-20261225.md)中的未提交工作区、固件配置、
两份清单、Image、initramfs、运行时 DTB 和 c1193 模块归档。
引导与测试源码清单 SHA-256 为 `40bff1994835ed824bd03fa39f9431764fde0c1c83773c24795636c6d62df9c3`。
官方内核预编译自 GCC 12.2.0，官方源码提交未知。
Linux Stable `3318f10fa28986dc5767444de585e00369c4ace3` 仅用于构建三个外置驱动。

初始为原生 7.3.10，启动 ID `f38771a4f5dc41ea94e13f5f2d4ee58d`。
先备份原清单、脚本和驱动。在设备上校验 Btrfs 根 UUID，逐文件重算两个槽的清单。
现有 c1193 模块目录中只有三个外置驱动的内容不同。临时替换这三项并核对全部 3,740 个文件。
临时安装[配套网络脚本](../../../devices/xiaomi/umi/rootfs-overlay/usr/local/sbin/umi-usb-network)，
SHA-256 为 `b32787b51739971ff4b0f47f8c8fffc5b837830390af311cfcf52c3dfbd532a1`。
两次 RAM 启动均从 ACM 读到完整 UMI_BOOTLOG/1，均在 DHCP 就绪前观察到主机 HTTP 000，
随后自动取得 172.16.42.2/24，未手配地址。

## 第一轮，官方 c1193

current 为官方 6.18.18.c1193-trim，previous 为项目 7.3.10。
ACM 与 SSH 均报告 c1193，内核报告 EFI v2.11 by Das U-Boot。
9.28 秒出现 ufshcd，13.55 秒挂载 sda34 的 Btrfs，19.70 秒 udev settle 完成。
86.43 秒进入 multi-user.target。66.97 和 152.03 秒的 SSH 采样启动 ID 一致，
三项外置驱动、QRTR、ACM 和 NCM 存在，根卷 UUID 和子卷 ID 5 一致。
ssh、trim_init、trim_nginx、usersrv、umi-usb-network、umi-usb-acm、docker 均 active。
USB 网络服务没有覆盖配置或重启，旧探针的恢复服务未安装。
主机数次请求 5666/login 返回 HTTP 200，未进行 Web 认证。
普通重启后回到原生 7.3.10，启动 ID `91cf76f9cb3f4baabb7711f6061b0fb6`。
恢复原网络脚本和三项驱动后再发起第二轮。

- 第二次 SSH 采样 SHA-256 为 `192eb939804d0d4b3283a279c24d7ccca6f7bd627f34cea12527329ef9d4a59d`。
- ACM 日志 SHA-256 为 `ee54f08b4bcc290f7aef924d5e1edef34bcad834321e1f3a95838c379b61f774`。

```umi-evidence
level: L3
claim: 无恢复计时器的官方 c1193 经动态 current 启动并提供 USB 管理访问
result: PASS
date: 2026-12-25
environment: Windows Fastboot、USB ACM 与 NCM、fnOS SSH，启动 ID 4e51a070ff2f43828bdd14fae26bccd5
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-fnos-efi-slots
source_sha: d80276f2339cb2f59894beae952d5d620a419dbe
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-slots 工作区构建，c1193 current
toolchain: U-Boot GCC 13.3.0、GNU ld 2.42
config: umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮用户授权连接设备进行真机验收并提供临时 SSH 登录
artifact_sha256: 582d6262da2a387063a551baccf43a0b33a96ce708a4594f235f7a18220a4bc3
commands: fastboot boot、ACM 采集、SSH、uname、findmnt、systemctl、sha256sum、curl
exit: 0
scope: 两次 SSH 现场采样退出 0，EFI、UFS、根卷、七项服务、DHCP、HTTP 200、普通重启恢复
not_covered: 完整硬件、认证访问、持久启动、跨重启回滚、安装器及 OTA
```

### 失败项与限制

- 26.10 秒 umiusb0 请求 DHCP，40.30 秒 umiusb0-ovs 激活并持有 172.16.42.1/24。
  物理口无租约并重试，85.83 秒 NetworkManager-wait-online 退出 1。
  初始原生系统、第二轮和最终原生系统也观察到该服务失败。
- 35 秒左右 msm-mdss、3da0000.iommu 的 arm-smmu 和 qcom-iris 均探测失败，错误为 -110。
- 设备树存在 mode-bootloader，未观察到 qcom-pon 绑定。未从 c1193 直接请求 Fastboot。
- [采集器](../../../tools/verify/collect-boot-evidence.sh)仅 USB 与充电快照一节失败。
  129.44 秒再次检查时 power_supply 下没有设备，无法取得充电与电池状态。
  完整报告 SHA-256 为 `99ee4cf47887d572220dcc0674b709a31ffcb70b1e6cd64d11cadd2a8e8511cc`。

```umi-evidence
level: L3
claim: 官方 c1193 提供采集器要求的充电电源节点
result: FAIL
date: 2026-12-25
environment: Windows Fastboot、USB ACM 与 NCM、fnOS SSH，启动 ID 4e51a070ff2f43828bdd14fae26bccd5
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-fnos-efi-slots
source_sha: d80276f2339cb2f59894beae952d5d620a419dbe
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-slots 工作区构建，c1193 current
toolchain: U-Boot GCC 13.3.0、GNU ld 2.42
config: umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮用户授权连接设备进行真机验收并提供临时 SSH 登录
artifact_sha256: 582d6262da2a387063a551baccf43a0b33a96ce708a4594f235f7a18220a4bc3
commands: collect-boot-evidence.sh 0、检查 /sys/class/power_supply
exit: 1
scope: 采集器退出 1，pm8150b-charger/uevent 缺失，其他段保留
not_covered: 物理充电电流、温控和电池保护状态
```

## 第二轮，current 缺失

临时移开 current.bin，保留 previous.bin。未发送手动选槽命令。
SSH 下确认 current 仍缺失，previous 文件、根 UUID 与三项载荷重算清单一致。
内核报告 7.3.10-csot-sm8250、EFI v2.11 by Das U-Boot。
5.82 秒出现 ufshcd，10.15 秒挂载原根卷，80.10 秒到达多用户模式。
USB 网络服务首次退出 3，自动重试一次后恢复。七项服务 active，主机 SSH 与 HTTP 200 通过。
未捕获固件决策行，依据磁盘状态、启动输入、EFI 来源和实际内核联合判定。

- 选槽复验 SHA-256 为 `f86f3725382c362dbd760c9e8546a3510a5130a75d1a89cb42fee83fb92c60ef`。
- 完整报告 SHA-256 为 `d2191655ecdc899e2ffad72fcb4c89c9bbac9e40e34ad02abb63a8463a510783`。

```umi-evidence
level: L3
claim: 缺少 current 时自动经 previous 交接项目内核并进入原有 fnOS
result: PASS
date: 2026-12-25
environment: Windows Fastboot、USB ACM 与 NCM、fnOS SSH，启动 ID d05063c0dcd04847af8a2cb66b827b79
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-fnos-efi-slots
source_sha: d80276f2339cb2f59894beae952d5d620a419dbe
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-slots 工作区构建，7.3.10 previous
toolchain: U-Boot GCC 13.3.0、GNU ld 2.42
config: umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮用户授权连接设备进行真机验收并提供临时 SSH 登录
artifact_sha256: 582d6262da2a387063a551baccf43a0b33a96ce708a4594f235f7a18220a4bc3
commands: 移开 current.bin、fastboot boot、ACM 采集、SSH、journalctl、清单重算、collect-boot-evidence.sh 0、curl
exit: 0
scope: 缺失清单时自动回退、UFS、根卷、七项服务与 USB 管理，采集器退出 0
not_covered: 损坏文件的真机回退、冷启动、EFI 返回、内核挂起和用户态失败后的回滚、OTA
```

## 恢复核验

已恢复两份原清单并移除本轮暂存副本。普通重启后原生 7.3.10 启动 ID 为
`c2ae8d2484904d0c90aa2128e622ac86`，未见 EFI 目录。
原有 previous 仍为[带计时器的历史探针](uboot-efi-slots-20261225.md)，未将本轮双槽留作持久配置。
Boot 分区在四份采集报告中的 SHA-256 均为
`f6becd4546da5b18e883eb015dab046319f440fe94999822d8a1d32f532904d3`。
两份清单、网络脚本、c1193 模块目录的 3,740 个文件均与验收前摘要一致。
根卷 UUID 一致，Btrfs 五项设备错误计数均为零。七项服务、SSH、HTTP 200、
原有五个电源节点均已恢复。wait-online 仍失败。
最终报告退出 0，SHA-256 为 `5692ff7bf2751ef5517615b07c2865e2037ff2077b4171a5c8fcc24b74e3019d`。
