# Umi Recovery M5 安装器验证

日期：2026-12-29。范围：锁定 ISO 的安装介质、受限写入回归和 Umi CSOT 的目标检查。

## 初版 Recovery 构建

复用已验收的 [7.3.11 CSOT 槽](umi-recovery-7311-20261229.md)。其配置启用了
`CONFIG_CRYPTO_USER_API_HASH`、`CONFIG_CRYPTO_SHA256` 和内建 Btrfs。
交叉编译静态 ARM64 安装器后加入 initramfs，使用同一 bundle 分别构建串口和菜单固件。
U-Boot 来源、ABL donor 和原厂 DTBO 均按构建锁校验，两种固件通过 12 项 DTBO 叠加预检。

| 产物 | SHA-256 |
| --- | --- |
| ARM64 安装器 | `71101ed113a24af64222516568577f471da0fce0787c901ff2b5d57df9a2905f` |
| Recovery 载荷 | `c3562a9d7e97b0c07004777c864b47dad41dee1576447b8e7d6a77d4fc35fdb7` |
| 串口固件 | `27d0eab33409c96f171b9a46dd4a24f3b2b17efcc8e46d3d5ed2288cf418a85a` |
| 菜单固件 | `84a5d77115c8760be7c47db790f575ab2aff6864a1b7154cb3d63f14a5535094` |

```umi-evidence
level: L2
claim: 构建含静态 ARM64 安装器的 7.3.11 Recovery，并封装配套固件
result: PASS
date: 2026-12-29
environment: WSL Ubuntu 24.04 x86_64
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-debt-consolidation
source_sha: 77f9c9c68cefa8dec4beec24737ad2c5fcc1985c
linux_sha: 5e357b17c0c27529e0b1b9f1cf9abac3050b4d6f
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: 7.3.11-csot-sm8250 / efi-recovery-serial / efi-recovery
toolchain: aarch64-linux-gnu-gcc 13.3.0、DTC 1.7.0、Python 3.12
config: 7.3.11 配置 SHA-256 e241cd8ce2a76cace0ef2c0cc587b40181665ce0941c0ed78b167897623ef42a，使用上表载荷构建两种 U-Boot 配置
artifact_sha256: c3562a9d7e97b0c07004777c864b47dad41dee1576447b8e7d6a77d4fc35fdb7
commands: build-installer.sh，build.py build --installer，U-Boot build.sh 构建串口与菜单配置
exit: 0
scope: 复用已有 Image、DTB 和基础 initramfs，编译并打包安装器，固件完成链接、预检及 Boot v2 封装。
not_covered: 不覆盖重新编译 Linux 7.3.11 或真机写入系统分区。
```

## 隔离回归

Recovery 专项 19 项通过。安装夹具覆盖坏源镜像头、备份 GPT 损坏、接收中断后重试、
写后摘要不匹配及成功写入。失败夹具核对超级块与保护范围，成功夹具核对镜像摘要、
主备 GPT、尾部数据标记和镜像末端之后的字节。Linux 主机检查脚本退出 0。

## 官方 ISO 安装介质

主机逐字节核对官方 1.2.1011 ISO 及 `trimfs.tgz` 的锁定摘要。使用既有 c1193 BSP
输出和本轮生成的试启动工具，构建 10,860,101,632 字节的系统镜像。
镜像 SHA-256 为 `6fe9c24964be086288e5ade0abdfe3f6aeec3b25c1e391608f4f62e3a4ffa988`，
官方内核适配审计 SHA-256 为 `835f864182934c947a73e227a7ab85f0f721f08261bdf57ff7781c93bcca8780`。
使用 btrfs-progs 6.14 组装并检查，`btrfs check --readonly` 未报告错误。
脚本、构建输出和镜像在私有工作目录留存。

同一完整镜像经主机发送器流式传入 4 KiB 扇区的 Linux loop 设备。夹具使用 256 GB 仿真
磁盘中的第 34 个分区，以 `O_DIRECT | O_EXCL` 打开该分区并调用安装器实际的接收、
写入和读回代码。读回校验和写后 `btrfs check --readonly` 通过。主备 GPT、厂商元数据、
尾部数据卷标记和另一模拟 LUN 的内容保持原样。

```umi-evidence
level: L1
claim: 完整官方 ISO 派生镜像经安装协议写入隔离块设备并读回通过
result: PASS
date: 2026-12-29
environment: WSL Ubuntu 24.04 x86_64，4 KiB Linux loop 块设备
source_sha: 77f9c9c68cefa8dec4beec24737ad2c5fcc1985c
artifact_sha256: 6fe9c24964be086288e5ade0abdfe3f6aeec3b25c1e391608f4f62e3a4ffa988
commands: Linux loop 受限写入夹具，send-install.py 传输函数，btrfs check --readonly
exit: 0
scope: 实际镜像长度，完整流式传输、块设备写入与读回、Btrfs 检查、主备 GPT 及保护标记比较。
not_covered: 使用管道代替 USB ACM，绕过设备树及真实 UFS 枚举。未覆盖真机写入或安装后引导。
```

## 真机探测问题与复测

初版在一台 Umi CSOT 上启动。第一次在 Linux ACM 就绪后立即检查目标失败，当时 UFS
尚未完成枚举。13:43 的重试在打开串口后等 18 秒，目标检查通过，确认系统分区容量
为 68,719,476,736 字节。故意提交错误的 PARTUUID 后，安装器在打开写入句柄前拒绝请求。
13:44，SSH 返回既有 c1275。后续在安装器加入有限时的 UFS 探测等待，保留对无效或
歧义目标的拒绝行为。

### 加入 UFS 探测等待后的构建

复用相同的 7.3.11 内核、DTB 和基础 initramfs，重新交叉编译安装器并生成配套固件。
串口与菜单固件各自通过全部 12 项 DTBO 叠加预检及产物清单校验。

| 产物 | SHA-256 |
| --- | --- |
| ARM64 安装器 | `22b3010abf0d61be89413e32baf4cda54e32772600b15d865c5397f59c922ffa` |
| Recovery 载荷 | `ac7fbf370f88500a9d595c63b3ca7d0d9eebbaac4f7e1147899808a3f4215e74` |
| 串口固件 | `a487c6c554c7a3867224b955b84560aba094dd0ab36a39d30e748d825eda1c74` |
| 菜单固件 | `e3e4f320c4dcb6eb2881790c9431e283fdeb469458516c347e86bef757e74f8d` |

Linux 配置摘要与初版相同。串口和菜单固件配置 SHA-256 分别为
`9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745`
和 `9bbe6ee2f1eb3e762d9dc21f1c397196f1f66f2f3b5c472339e52d56a2e420b3`。

13:46，刷入新 `recovery` 并重启，Fastboot 发送、写入和重启均成功。13:47，SSH
返回 c1275，随后临时启动串口固件。U-Boot 校验三个载荷并经 EFI 启动 Recovery。
13:48，打开 Linux ACM 后直接请求安装目标，没有在主机另加等待。安装器识别
68,719,476,736 字节的 `userdata`，两份 GPT 的合并 SHA-256 为
`cb8e0e42c1cd7233b5ec4a8ebaf63c85dc152fc763feb581978b51c5c8269fbd`，
与初版延时复查一致。错误 PARTUUID 再次在打开写入句柄前被拒绝。

13:49，退出 Recovery，SSH 确认既有 fnOS 重启。随后将对应的菜单固件刷入 `boot`
并重启。13:50，SSH 登录新启动的 `6.18.18.c1275-trim`，Btrfs 根和 ZFS 数据卷
`/vol1` 已挂载，管理页面返回 HTTP 200。Fastboot 探测 `super` 时报告
`unknown command`，两个指定分区的发送和写入均为 OKAY。主机操作日志 SHA-256 为
`8ddc55a0e1701a6dec9b946b3540936c50c16164635ca9169e0b4eefbd4ac6ca`。

```umi-evidence
level: L3
claim: Umi CSOT 经 EFI 启动 M5 Recovery，识别内置目标、拒绝错误 PARTUUID 并返回既有 fnOS
result: PASS
date: 2026-12-29
environment: Windows x64，Fastboot、USB ACM、USB NCM SSH
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-debt-consolidation
source_sha: 9e63edda90e83de7712f4c31904df34755e291bb
linux_sha: 5e357b17c0c27529e0b1b9f1cf9abac3050b4d6f
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: 7.3.11-csot-sm8250 / efi-recovery-serial / efi-recovery
toolchain: Ubuntu 24.04 aarch64-linux-gnu-gcc 13.3.0、Binutils 2.42、DTC 1.7.0；主机 Python 3.14
config: Linux 配置沿用初版，两种 U-Boot 配置和 Boot 镜像摘要见上方记录
device: Xiaomi Mi 10 (umi)
variant: CSOT，256 GB UFS
authorization: 2026-12-29 本轮用户授权真机启动和固件刷写
artifact_sha256: ac7fbf370f88500a9d595c63b3ca7d0d9eebbaac4f7e1147899808a3f4215e74
commands: fastboot flash recovery 后重启；fastboot boot 串口固件；经 ACM 进入 Recovery 并执行目标检查与错误 PARTUUID 请求；fastboot flash boot 后重启，核对 SSH、挂载和管理页
exit: 0
scope: 刷入配套 Recovery 和菜单固件，验证独立 EFI 交接、真机只读目标检查、错误请求拒绝及既有 c1275 的默认启动路径。
not_covered: 人工点选 Recovery、写入 userdata、安装 c1193 后首启、保留数据重装、物理掉电恢复和 OTA。
```
