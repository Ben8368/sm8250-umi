# Umi 动态槽 RAM 启动记录

2026-12-25，Windows 主机时间。设备时钟显示 12 月 24 日，以启动 ID 和单调时间区分会话。
用户允许暂存启动文件和独立模块目录，重启并临时启动两套内核。未刷写 Boot、
DTBO、GPT，未运行 OTA。设备专属 DTB、清单、原始日志与凭据只留在本地。

## 构建与输入

基于下列 Git 基线的未提交工作区。构建输入清单在本地
`out/umi-fnos-abi-20261225/host/SHA256SUMS`，清单 SHA-256 为
`a0d4047538aeb2d14fc8e122b2591a7daaf1458c82b85154cac3131f7a9f69f8`。
修改前工作区构建快照 `ci-snapshot.tar` 的 SHA-256 为
`1aeece43303f750644c9b574404efc17726cef7ca6b8ea0449320fb7761d57ca`。
同级 `ram/` 保存本次 Fastboot、串口与 SSH 记录。

## 项目内核

复用[已核对的 7.3.10 包](uefi-gpt-mirror-20261224.md)，Boot 文件 SHA-256 为
`d1df9fe38df72d520b716525a20fa5a0c715740a6c53b7535ee133894853f6b2`。
用[发布工具](../../../boot/loaders/u-boot/publish-slot.py)建立 current，
保留固定配置原目录。新清单 SHA-256 为
`18c5838ac66fd0dbe8956645665fb7869d2637a5039b01923f5ddaac332169ac`。

- Image SHA-256 为 `3e7daa241b9b3e09eed1af4be5e58eada3c70a9cb0a6f088185193742c30fee3`。
- initramfs SHA-256 为 `a5eee1d9d7159fd9fcaec927f22454df4a5f2b865207cf594f951482067e6a6a`。
- 两槽共用的运行时 DTB SHA-256 为 `7c9894c6a11ad41c7cbb7506f327485087c624f2bf9e90e34a1a542299e7754d`。

ACM 收到完整启动摘要。USB 网络首次连接超时，DHCP 就绪后 SSH 成功。
Linux 报告 EFI v2.11 by Das U-Boot，6.83 秒出现 scsi host0 ufshcd，
9.12 秒首次挂载 sda34。根卷 UUID 匹配，Btrfs 子卷 ID 5。
trim_init、trim_nginx、usersrv、ssh、umi-usb-network 和 umi-usb-acm
均 active，主机请求登录页返回 HTTP 200。普通重启后 EFI 目录消失，
原生 7.3.10 的同一根卷、六项服务和登录页复验通过。

```umi-evidence
level: L3
claim: Umi 通过动态 current 清单进入 7.3.10 Linux EFI 及现有 fnOS 服务
result: PASS
date: 2026-12-25
environment: Windows Fastboot、USB ACM、NCM 与 fnOS SSH
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-fnos-efi-slots
source_sha: 489640f41014abfb3437c69c65225de3565c08d8
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-slots 工作区构建，项目内核
toolchain: GCC 13.3.0、GNU ld 2.42
config: umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮用户允许暂存文件、重启和 RAM 测试两套内核
artifact_sha256: a4fee6dbc0b1fe562616d8ca42e420e8f3cc2fd459a19f309f776c0e97ce5285
commands: publish-slot.py、fastboot boot、uname、findmnt、dmesg、systemctl、curl
exit: 0
scope: 动态 current、UFS、根卷、指定用户态服务、重启回原生
not_covered: 持久启动、previous 交接、冷启动、自动回滚、安装器及 OTA
```

## 官方装机内核 c1193

从[锁定 ISO](../../../distributions/fnos/sources/fnos-arm64-uefi-iso.lock) 的 trimfs 提取
6.18.18.c1193-trim，解压 Image 后未改其字节。各轮复用上面的 U-Boot、DTB 和现有根卷。
官方内核源码提交未知。Linux Stable `3318f10fa28986dc5767444de585e00369c4ace3`
只对应 gcc-sm8250、pinctrl-sm8250 和 SM8250 互连三个外置驱动，使用官方头文件和
Module.symvers，24 项导入 CRC 匹配，未生成 BTF。完整模块目录独立暂存。

- Image SHA-256 为 `e3c4b739f94456c490e819f77d0a3c3991851b60a11e70a6e2a89aee16a7a173`。
- 模块包 SHA-256 为 `c66627b243e334467b84b1131dd4405754880ac72dd0095fceb188876770524b`。
- 各轮测试 initramfs 临时加入 ramoops、panic 恢复和 /run 下的重启服务。
  另存的无计时器候选 initramfs SHA-256 为
  `98b55ef9a25c32c7b908f89f62d73f39ef0da4f9e1520d9bb09780c2dcff8666`，
  未直接启动。下面日志摘要均对应私有目录中恢复后采集的文件。

### 第一次，udev 超时

initramfs SHA-256 为 `30e639cb2454f9e6af11a94e06bc6ee88059bfdde19ac9dadaf94e4cecce96ea`。
9.68 秒出现 ufshcd，12.24 秒挂载 sda34 Btrfs，13.19 秒进入 systemd。
17.16 秒 ath11k 的 QMI 路径调用 __sock_create、__request_module，出现 kmod.c:143 警告。
137.56 秒 udev settle 失败。145 秒延时重启未按期完成，466 秒仍有加载进程。
用户照片中约 647 秒停在 Rebooting，后续用户报告已恢复，无法确认能否自行复位。

- 内核日志 SHA-256 为 `020a0544f807edbbf2a41d3ee9e30f67473e637138457816deec63997265cedb`。
- 系统日志 SHA-256 为 `e435721a7e26006013f792166b9986e62e21aff9e57a8aff3b293bb73822e361`。

```umi-evidence
level: L3
claim: 首次官方内核启动等待 udev 完成
result: FAIL
date: 2026-12-25
environment: Windows Fastboot，U-Boot EFI 2.11，现有 fnOS 根卷，启动 ID 76bfbca74b2a4442a8dae7c5bc695bd5
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-fnos-efi-slots
source_sha: 489640f41014abfb3437c69c65225de3565c08d8
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-slots 工作区构建，c1193 probe1
toolchain: 外置驱动 GCC 13.3.0，官方预编译内核 GCC 12.2.0
config: umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮允许暂存文件、重启和 RAM 测试两套内核
artifact_sha256: a4fee6dbc0b1fe562616d8ca42e420e8f3cc2fd459a19f309f776c0e97ce5285
commands: fastboot boot、journalctl 按启动 ID 回读 systemd-udev-settle.service
exit: 1
scope: EFI、UFS、Btrfs 已到达，udev settle 退出 1
not_covered: 服务可用性、自动复位、OTA
```

### 第二次，提前加载 QRTR 与 USB 模块

initramfs SHA-256 为 `7cc97b3cda66d991b85dc337685d920b52b4feb0b37c8211ad32f8c55386344d`。
测试包 SHA-256 为 `7a92be87b67ad16465c0f815bb0bde4f63a8965cd028a7a281c8618636afc50b`。
9.27 秒注册 QRTR，9.79 秒出现 ufshcd，12.20 秒挂载根卷。未再观察到上述警告。
18.73 秒 udev settle 完成。蓝牙 UART 在 20.27 和 58.03 秒报告完成。
SSH 开始监听，trim_init 完成，usersrv、Docker、trim_nginx 相继启动。
NetworkManager-wait-online 在 84.72 秒失败，85.31 秒达到 multi-user.target。
延时 175 秒的恢复服务在约 190.68 秒结束，系统自动重启回原生 7.3.10。

USB 网络服务退出 1，重试计数达到 32。主机未完成 SSH 登录，HTTP 000。
显示、GPU SMMU、Iris 超时及 cpufreq 的 ICC 路径问题仍待处理。

- 内核日志 SHA-256 为 `c39b5c95f99872f2e76541207ad8f7c0a4641029d6e967192c301052edf3079d`。
- 系统日志 SHA-256 为 `c6f2307d933f5be39d9bea462c5f45b40501a2166b8928b0d5d475ce20a35930`。

```umi-evidence
level: L3
claim: 官方内核经 EFI 挂载现有根卷并进入 fnOS 多用户模式
result: PASS
date: 2026-12-25
environment: Windows Fastboot，U-Boot EFI 2.11，现有 fnOS 根卷，启动 ID 9261d9039f0b43cf99ac683274230f01
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-fnos-efi-slots
source_sha: 489640f41014abfb3437c69c65225de3565c08d8
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-slots 工作区构建，c1193 probe2
toolchain: 外置驱动 GCC 13.3.0，官方预编译内核 GCC 12.2.0
config: umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮允许暂存文件、重启和 RAM 测试两套内核
artifact_sha256: a4fee6dbc0b1fe562616d8ca42e420e8f3cc2fd459a19f309f776c0e97ce5285
commands: fastboot boot、恢复后 SSH 执行 journalctl 回读指定启动的内核和系统日志
exit: 0
scope: 日志回读成功，确认 EFI、UFS、Btrfs、核心服务启动、multi-user.target 和定时恢复
not_covered: USB 网络实测失败，未验完整硬件、ISO 安装器、其他内核、持久切换、回滚或 OTA
```

### 第三次，区分本机服务与 USB 接入

用 /run 中的 systemd 覆盖临时运行仓库 USB 网络脚本并记录参数长度和接口名。
initramfs SHA-256 为 `b5fd43cc6fd36b14342d34853b6477aa5e41722d2002bcd5ffebe0c8bfab4a2d`。
测试包 SHA-256 为 `56fd2595cba26f8bce08e13be13d32a5afeec4553d3e6b173cfe3cf0163100fd`。
configfs 的 ifname 为 `umiusb%d` 加换行，实际网卡为 umiusb0。
host_addr 两种读取方法均得到有效的 17 字符地址，脚本先在 ifname 精确匹配处退出。
50.25 秒起设备本机登录页返回 HTTP 200，Windows 只取得链路本地地址，
主机 HTTP 000。串口收到 c1193 启动摘要。自动恢复后才从主机取得原生系统 HTTP 200。

- 内核日志 SHA-256 为 `6ab410e494ffb7784a7c339a2bb0ff007d8e282764776b75b62449bd7b692e97`。
- 系统日志 SHA-256 为 `b3f6ab24d9393a7c8690cfeae320ae708e5d88d32fcd2e2e161b152d19587091`。

```umi-evidence
level: L3
claim: 官方内核上通过原有网络脚本建立 USB 管理连接
result: FAIL
date: 2026-12-25
environment: Windows Fastboot，U-Boot EFI 2.11，现有 fnOS 根卷，启动 ID 3bfa75ed27e349c98700fe6546586f58
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-fnos-efi-slots
source_sha: 489640f41014abfb3437c69c65225de3565c08d8
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-slots 工作区构建，c1193 probe3
toolchain: 外置驱动 GCC 13.3.0，官方预编译内核 GCC 12.2.0
config: umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮允许暂存文件、重启和 RAM 测试两套内核
artifact_sha256: a4fee6dbc0b1fe562616d8ca42e420e8f3cc2fd459a19f309f776c0e97ce5285
commands: fastboot boot、串口采集、curl、journalctl 回读 umi-usb-network.service
exit: 1
scope: 网络服务进程退出 1，本机 HTTP 200，USB DHCP 未就绪
not_covered: 主机登录、安装器及 OTA
```

### 第四次，USB DHCP、SSH 与登录页

保持 c1193、DTB、外置模块不变。用 /run 覆盖执行修订后的
[USB 网络脚本](../../../devices/xiaomi/umi/rootfs-overlay/usr/local/sbin/umi-usb-network)，
同时保留第三轮诊断。仅在 umiusb0 的 gadget 父目录与 Umi 控制器一致时接受模板名。
本机记录的控制器为 a600000.usb，实际设备为其下的 gadget.0。

- 网络脚本 SHA-256 为 `b32787b51739971ff4b0f47f8c8fffc5b837830390af311cfcf52c3dfbd532a1`。
- 测试包 SHA-256 为 `f0bb7e65ba20efc2b7ae6d817134facd95c11b179020923f3de5d2612f68ad1c`。
- initramfs SHA-256 为 `7aa57b0b6cb97c95efd68152d1e9755f34b10d32e3cf39d04aa1ffc64bde8fcc`。
- 内核日志 SHA-256 为 `347e5684bc8ab986e6f5c9e9fa5c1e4c576b03edde69d3a0e7c1004adc3fdd30`。
- 系统日志 SHA-256 为 `94cff6525532ee3af368aad78176e6a980e5c9394b6dc5fdac99d93ff68ae8c9`。
- 主机轮询日志 SHA-256 为 `5ae572dabc471c52d2fe58244b160ca7d2181e4d3b876e23303b80b2e0d3e3b8`。
- 第二次 SSH 采样 SHA-256 为 `762b1d1a4b2a5ec8102cee2631b8e00d97bea3d7945f85c6a62fd615f0213041`。

14.69 秒首次挂载 Btrfs，本次节点为 sde34，根卷 UUID 与参考槽一致。
Windows 获得 DHCP 地址 172.16.42.2/24，三次访问 172.16.42.1:5666/login 均返回 HTTP 200。
三次 SSH 登录后，设备 uptime 分别为 60.48、89.58 和 117.23 秒，启动 ID 一致。
uname 为 6.18.18.c1193-trim，EFI 目录存在，三个外置驱动、QRTR、ACM、NCM 均已加载。
ssh、trim_init、trim_nginx、usersrv、umi-usb-network、umi-usb-acm、docker 均 active，
USB 网络服务重启次数为 0。未进行 Web 登录认证。

设备端物理口仍请求 DHCP，86.98 秒 NetworkManager-wait-online 失败，87.56 秒进入
multi-user.target。显示、GPU SMMU 和 Iris 仍报告 -110。120 秒恢复计时器在约
138.24 秒触发重启。恢复后再次核对原生 7.3.10、根卷 UUID、七项服务、SSH 和
HTTP 200，临时脚本和计时器均消失。手动恢复 current 为项目槽，previous 为本次测试槽
`23a26da33311dee38ad8c04ed42f48da5cfc836538cfc6a8babf76b2921b37c2`，
其中仍含计时器。未替换已安装系统的网络脚本。

```umi-evidence
level: L3
claim: 官方 c1193 在 Umi 上经动态槽进入 fnOS 并提供 USB 管理访问
result: PASS
date: 2026-12-25
environment: Windows Fastboot，U-Boot EFI 2.11，现有 fnOS 根卷，启动 ID 30a897bffd6d4600b14c18dbf5becd6a
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-fnos-efi-slots
source_sha: 489640f41014abfb3437c69c65225de3565c08d8
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-slots 工作区构建，c1193 probe4，临时网络服务覆盖
toolchain: 外置驱动 GCC 13.3.0，官方预编译内核 GCC 12.2.0
config: umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮允许暂存文件、重启和 RAM 测试两套内核
artifact_sha256: a4fee6dbc0b1fe562616d8ca42e420e8f3cc2fd459a19f309f776c0e97ce5285
commands: fastboot boot、Get-NetIPAddress、curl、SSH、uname、findmnt、systemctl、journalctl
exit: 0
scope: 三次 SSH 采样退出 0，主机 DHCP、HTTP 200、七项服务和原生恢复通过
not_covered: wait-online 失败，未验认证、完整硬件、无计时器冷启动、自动回滚、ISO 安装器或 OTA
```
