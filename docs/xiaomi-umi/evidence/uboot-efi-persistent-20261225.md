# Umi U-Boot EFI 与持久启动验收

2026-12-25，Xiaomi Mi 10 CSOT。用户授权验证压缩 extent、Linux 交接与
持久启动，并提供 fnOS 管理会话。测试后已将原 Boot 分区备份刷回，原生
fnOS 恢复。仅写入 Boot 分区及根卷中新建的 `/.umi-boot/` 测试文件，
未写 DTBO 或 GPT。

## 压缩读取与 EFI 应用

- Linux 对独立的 4 MiB 探针执行 Zstd 压缩整理。Btrfs TREE_SEARCH 显示
  32 个 extent 均为压缩类型 3。U-Boot 从同一文件读出 4 MiB，CRC32 为
  `facc59b2`，SHA-256 为
  `738d4a4b36e776a54bc51cb9c039539cfd096b8fcc795339eea62c0a28292e5c`，
  与 Linux 一致。
- 将 U-Boot 上游 AArch64 EFI 示例作为文件从 Btrfs 加载，SHA-256 校验后
  执行 `bootefi`。串口输出 `Hello, world!`、`Running on UEFI 2.11`、
  `Firmware vendor: Das U-Boot`，应用返回命令行。该调用使用内存设备路径。
- 启动槽取自该设备 Boot 镜像的 Linux Image 与 initramfs。DTB 使用该设备
  原生启动后的运行时 FDT，移除旧 initrd 地址、随机种子和 bootargs。
  它的内存范围与 U-Boot 控制树一致。本次文件含设备专属信息，仅本地保留。

```umi-evidence
level: L3
claim: Umi CSOT 从 Btrfs 读取 Zstd extent 并执行 EFI 示例和 Linux EFI Stub
result: PASS
date: 2026-12-25
environment: Windows Fastboot、USB ACM、fnOS SSH
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-uboot-serial
source_sha: 6cc98380f0aa61a8e13d383ffd0939cca30771df
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-lab 工作区实验构建
toolchain: GCC 13.3.0、GNU ld 2.42
config: umi.config.resolved SHA-256 072fcea0c332c08f3a0ae7b6efb666be04cfeafd4a82568ca5081ee4c77ffc04
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮用户要求真机验证并提供管理会话
artifact_sha256: ca22f2cc8d99599012716273606cd43b8e67d3e66e5a888d4e15bf6299b6c494
commands: fastboot boot、load、hash、crc32、bootefi、TREE_SEARCH、SSH
exit: NOT APPLICABLE: U-Boot 命令通过串口回显判定，SSH 与 Fastboot 成功
scope: Zstd 文件读取、EFI 示例返回、Linux EFI 启动至 fnOS 服务
not_covered: EFI 文件系统协议、持久变量、Secure Boot、其他 EFI 应用
```

## 固定配置持久启动

实验 Boot 的槽大小、摘要、根参数在构建时固化。先临时启动同一镜像，
随后将它写入 Boot 并重启。Linux 两次均报告
`EFI v2.11 by Das U-Boot`，重新枚举 UFS、挂载 Btrfs 根卷。
SSH 可用，`trim_init`、`trim_nginx`、`usersrv` 和 USB 网络服务 active。
恢复备份后重新启动，确认无 EFI sysfs，原生 fnOS 服务运行。

该实验没有实现运行时读取槽配置、更新器、多内核管理或自动回滚。
未执行断电冷启动、OTA、失败回退和长期负载验收。
测试留下 `/.umi-boot/current/`、`probe.bin` 和 `hello.efi`。

本次基于上列 Git 基线的未提交工作区构建。已按输入摘要核对本地
`source-snapshot/` 中的源码快照。精确构建输入清单保存在本地
`out/umi-uboot-efi-slot-20261225/persistent/SHA256SUMS`，其 SHA-256 为
`78f33dd5402ecb28f5c1dd9a4885dbfbdf276d0d843f062fb382e3302d6aa1ee`。
同目录 `compiled.env` 含私有根参数，SHA-256 为
`b7c30f10c1c694f1e1ab6c5e9bea0d5eba241c2c7d5c38f03b7039310a25d28`。
串口、刷写和恢复日志保存在本地验收目录。原 Boot 分区备份 SHA-256 为
`f6becd4546da5b18e883eb015dab046319f440fe94999822d8a1d32f532904d3`。

```umi-evidence
level: L3
claim: Umi CSOT 写入固定配置 U-Boot 后重启进入 Linux EFI 和 fnOS
result: PASS
date: 2026-12-25
environment: Windows Fastboot、USB ACM、fnOS SSH
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-uboot-serial
source_sha: 6cc98380f0aa61a8e13d383ffd0939cca30771df
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-persistent 固定配置实验构建
toolchain: GCC 13.3.0、GNU ld 2.42
config: umi.config.resolved SHA-256 072fcea0c332c08f3a0ae7b6efb666be04cfeafd4a82568ca5081ee4c77ffc04
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮用户要求持久启动验收并提供管理会话
artifact_sha256: 7623cc135703c488f9a593596052ff7082e71cfd433db595506854781fda268c
commands: fastboot boot、fastboot flash boot、fastboot reboot、SSH、dmesg、systemctl
exit: 0
scope: 写入 Boot 后重启成功，EFI、根卷和指定服务通过，原 Boot 已恢复
not_covered: 断电冷启动、自动回滚、更新、多内核管理、EFI 变量持久化
```

## EFI 启动管理与 Btrfs 路径

初次通过 `bootefi bootmgr` 加载 Btrfs 上的 `/.umi-boot/hello.efi`
失败。上游路径清理把点开头的目录名当作 `.` 路径段。实验配置加入
[路径修补](../../../boot/loaders/u-boot/efi-path-readonly.patch)后，通过
`efidebug boot add` 和 `boot order` 设置内存中的启动项。
`bootefi bootmgr` 成功执行示例，串口显示 UEFI 2.11、Das U-Boot、
文件路径及对应的 SCSI/GPT 启动设备，应用返回命令行。重启后恢复原生 fnOS。
这次使用 RAM 临时启动的修补镜像，没有再次写入 Boot。

```umi-evidence
level: L3
claim: Umi CSOT 通过内存 BootOrder 从 Btrfs 加载 EFI 示例
result: PASS
date: 2026-12-25
environment: Windows Fastboot、USB ACM、fnOS SSH
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-uboot-serial
source_sha: 6cc98380f0aa61a8e13d383ffd0939cca30771df
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-lab 工作区路径修补实验构建
toolchain: GCC 13.3.0、GNU ld 2.42
config: umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮用户要求标准 EFI 支持及真机验证
artifact_sha256: 28bb6c0cec4b7f2501077f2cc3b4c080f661c34683f60fece6187067b3e5c148
commands: fastboot boot、efidebug boot add、efidebug boot order、bootefi bootmgr、reset
exit: NOT APPLICABLE: 通过串口应用输出与返回提示符判定
scope: Btrfs 分区 EFI 文件系统协议及内存启动项加载示例
not_covered: 持久变量、自动发现、GRUB、Secure Boot、完整 UEFI 符合性
```

构建清单保存在本地验收目录的 `efi-path-v2.SHA256SUMS`，SHA-256 为
`6fec8b87f8d4eea3f9ce3e06db84822d68f42c861228185b9794401ea425d138`。
串口日志为 `efi-path-v2-serial.log`。

## 含路径修补的固定配置复验

使用修补后的 `efi-persistent` 构建再次验证。先经 Fastboot 临时启动，
再写入 Boot 并重启。SSH 验收显示 `EFI v2.11 by Das U-Boot`、
Btrfs 根卷及四项服务 active。已刷回原 Boot 并恢复原生启动。
本地 `final/` 保留构建清单、源码输入快照和日志。清单 SHA-256 为
`910767e14b9442d11971db46b0ab186f83262d0968502aaf6a614fbb78b343eb`。

```umi-evidence
level: L3
claim: Umi CSOT 含 EFI 路径修补的固定配置镜像写入 Boot 后启动 fnOS
result: PASS
date: 2026-12-25
environment: Windows Fastboot、USB ACM、fnOS SSH
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-uboot-serial
source_sha: 6cc98380f0aa61a8e13d383ffd0939cca30771df
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-persistent 路径修补工作区构建
toolchain: GCC 13.3.0、GNU ld 2.42
config: umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮用户要求持久启动验收并提供管理会话
artifact_sha256: 24316d11216c139b817c19aadcd32481f320ce8069eb336f8e747f734bfe7b3a
commands: fastboot boot、fastboot flash boot、fastboot reboot、SSH、dmesg、systemctl
exit: 0
scope: 固定配置写入 Boot 后重启，EFI、Btrfs 根卷和指定服务通过
not_covered: 断电冷启动、运行时槽配置、自动回滚、EFI 持久变量
```
