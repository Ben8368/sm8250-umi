# Umi 保留数据重装与试启动异常恢复

日期：2026-12-29。范围：非空卷、受控中断和内核试启动。Windows 主机时间 UTC+8。真机为同一台 Xiaomi Mi 10 Umi CSOT，256 GB UFS。离线安装阶段未联网，后续官方更新使用测试 Wi-Fi。设备离线期间时钟有偏差，时长按主机记录计算。

## 输入

基线为 `3460d40062979ddc6522c9894a40bd5a89c65df9` 加本地未提交改动。下列摘要绑定实测版本，不将工作区结果归到基线提交。外部日志见[证据索引](../evidence-index.md#umi-reliability-20261229)。

更正（2026-12-29）：以上为测试时的工作区说明。五条记录的 `source_sha` 绑定后续提交 `626169a3d99e2dbaf37805f30ef04a2b912d535c`。首轮 `build.sh` 和 `umi-slot.c` 的摘要与该提交不同，具体版本见上述索引。

| 输入 | SHA-256 |
| --- | --- |
| 1.2.1011 ISO 派生 c1193 镜像，10,860,101,632 字节 | `6fe9c24964be086288e5ade0abdfe3f6aeec3b25c1e391608f4f62e3a4ffa988` |
| 入口串口固件，Fastboot 临时启动 | `a487c6c554c7a3867224b955b84560aba094dd0ab36a39d30e748d825eda1c74` |
| 常规 Recovery 载荷 | `ac7fbf370f88500a9d595c63b3ca7d0d9eebbaac4f7e1147899808a3f4215e74` |
| 首轮菜单固件，自动转入 Recovery | `9659ac3e0320e6a8b027c23a6014ef7bcc7e472c670c376798423063c7b59f47` |
| 第二版菜单固件，支持冗余请求 | `5e5c84aea3009f01c499ebea9306d94c429a987acf6a3ab17d06174995b4f84e` |
| 两版菜单的解析配置 | `9bbe6ee2f1eb3e762d9dc21f1c397196f1f66f2f3b5c472339e52d56a2e420b3` |
| c1193 请求驱动源码 | `2f030529bd9427b161f0841f280cff493e58aa8d27ff6856cc3b1bc614522c8c` |
| c1193 请求模块，设备端源码戳与上行一致 | `d3afc75a00abd80034f9cd8eb2634e5e675dd5a85c16e8d6643bd60bc7915581` |

## 非空卷与安装中断

只向独立 ZFS 卷的专用目录新增两个 8 MiB 文件。保留系统外的 JSON 基线，覆盖池和数据集 GUID、目录及文件的数字属主、组、模式、可见 xattr 摘要、文件大小和内容。重装覆盖 64 GiB userdata 上的系统，需重新创建管理员并导入卷。

16:20:48，主机发出 8 MiB 后停传。30 秒后安装器报告不完整，返回菜单。16:21:19 选择重启，未再指定 Recovery。16:21:42 自动出现安装入口。两次入口报告的 GPT 摘要均为 `cb8e0e42c1cd7233b5ec4a8ebaf63c85dc152fc763feb581978b51c5c8269fbd`。完整重发后 16:27:01 返回 DONE，16:28:12 读到 c1193、Btrfs 和 WebUI HTTP 200。单次重装未重新扫描全部 LUN，离线保护范围见[此前独立实测](umi-recovery-m5-hardware-20261229.md)。

导入后两个文件和目录的全部记录一致。普通测试账号能读回自己的 owner.bin，SHA-256 为 `3920630e63b8dbd605b4e9c350d31c0f842a35915245628a54b6b45614d5d3e1`。root 创建的 sample.bin 由 root 读取，普通账号读取受拒。原 UID 和 ACL 字节一致不保证任意账号可访问。WebUI 存储登记与 Linux 导入分开判断。

```umi-evidence
level: L3
claim: 停传后重启自动进入 Recovery，完整重发后启动 c1193，重新导入独立 ZFS 卷并读回非空测试文件
result: PASS
date: 2026-12-29
environment: Windows、Fastboot、USB ACM/NCM、fnOS 1.2.1011
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-reinstall-ota-recovery
source_sha: 626169a3d99e2dbaf37805f30ef04a2b912d535c
linux_sha: 5e357b17c0c27529e0b1b9f1cf9abac3050b4d6f
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: Recovery 7.3.11-csot-sm8250、efi-recovery-serial、efi-recovery
toolchain: GCC 13.3.0、Binutils 2.42、DTC 1.7.0、主机 Python 3.14
config: 首轮菜单与载荷见输入表，工作区 efi-recovery.env 和 umi-menu.c 摘要见证据索引
device: Xiaomi Mi 10 Umi
variant: CSOT，256 GB UFS
authorization: 2026-12-29 用户允许重装 userdata、更新 Boot 和 Recovery、重启、导入原卷并创建专用测试目录
artifact_sha256: 6fe9c24964be086288e5ade0abdfe3f6aeec3b25c1e391608f4f62e3a4ffa988
commands: 通过 USB 安装协议停传、菜单重启、完整重发，使用 umi-volume-proof.py 采集前后清单并以文件属主读回
exit: NOT APPLICABLE: 分步验收，按安装器 DONE、自动返回入口、系统启动与两份清单逐字节相同判断
scope: 上述单机单卷与测试目录，重装后手动导入
not_covered: 真机物理掉电、自动续传、WebUI 自动接管、任意用户授权迁移、全盘跨启动内容相同
```

## 候选挂起与回退

旧请求页一次试启动返回 slot-rejected，候选 ID 与读到的 ID 有 10 位不同，变化原因未确定。第二版固件对 31 份副本逐位要求至少 20 票，解码后仍须精确匹配候选清单。采用相同 c1193 内核和独立候选 initramfs，在 init-bottom 前仅当守护摘要匹配时持久化启动标记、同步并循环等待。夹具不自行触发重启。

| 轮次 | 候选 ID | 候选运行秒数（写标记时） |
| --- | --- | --- |
| 第二版第一次 | `084167ee50f626032468fa3577e15b5e440f0ea753dba05fd72706e32d3c51ab` | 18.73 |
| 第二版复测 | `16bf1ba8bc60743c1249976265e891fefdf1792940d696b324787ab9eda255ca` | 19.16 |

复测于 16:48:50 发起正常重启，16:55:06 状态页恢复，间隔约 376 秒。中途 TCP 可连接但 SSH 握手失败，未将端口可连接作为恢复判据。回读标记中的 umi.trial、umi.slot 和守护摘要均等于复测 ID，启动 ID 与稳定槽不同。两次返回稳定槽均显示 request-missing，表示该次稳定启动没有有效请求，单独不足以证明候选执行。复测 current.bin 与原清单相同，rolled-back.bin 摘要为 `00cabcf3336531f7de6bbd4fe431d2ea29494c31e89700a6cd66a768073c2a61`。确认服务退出 0，WebUI 200，ZFS 池健康，卷读写挂载，文件核对通过。

未取得独立复位原因。不能从时长推断具体由正常重启、紧急重启或硬件看门狗完成。本次与[此前打开硬件看门狗后停止喂狗的试验](uboot-trial-diagnostics-20261228.md)注入点不同。

```umi-evidence
level: L3
claim: c1193 试启动进入带守护的 initramfs 挂起夹具后，无人干预恢复稳定槽和管理连接
result: PASS
date: 2026-12-29
environment: Windows 主机、USB NCM、fnOS c1193
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-reinstall-ota-recovery
source_sha: 626169a3d99e2dbaf37805f30ef04a2b912d535c
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-recovery、UMITRY02、6.18.18.c1193-trim
toolchain: GCC 13.3.0、Binutils 2.42、设备 GCC 12.2.0、Make 4.3
config: 第二版菜单见输入表，复测 initramfs SHA-256 5a2317234cb36d30f70971dd224e8243c1b27e7a25e35eafae8a82d118b81a0b
device: Xiaomi Mi 10 Umi
variant: CSOT，256 GB UFS
authorization: 2026-12-29 用户授权更新 Boot、试启动、重启与临时 SSH
artifact_sha256: 5e5c84aea3009f01c499ebea9306d94c429a987acf6a3ab17d06174995b4f84e
commands: 注册独立候选、发起一次暖重启、轮询状态页，恢复后 SSH 核对启动标记、清单、管理服务及卷
exit: NOT APPLICABLE: 端到端观察，候选标记与回退槽相符，后续 SSH 检查成功，确认服务退出 0
scope: 挂起时内核可调度，复测卷由临时服务按 GUID 导入
not_covered: 硬件复位归因、内核完全锁死、物理断电、软件包与用户数据回滚
```

## 主机故障模拟

安装器夹具在 4 个 fdatasync 成功后及 7 个 pwrite 成功后分别强制退出，跳过错误清理。覆盖第一次清零后仍保留旧备份、两个副本均无效、主体写到一半、读回后依次提交备份及主副本。每个位置检查超级块、测试数据和写入范围，完整重发后再核验两份副本。只能观察主机文件系统可见字节，无法复现 UFS 缓存丢失或扇区撕裂。

```umi-evidence
level: L1
claim: 安装器 11 个中断位置均可重新完整安装，试启动守护、请求解码及 ZFS 身份回归通过
result: PASS
date: 2026-12-29
environment: Ubuntu 24.04 WSL，基线加工作区改动，测试输入清单 SHA-256 d6b6a39dbdf3afc1256c1fa8e69b973be2500c62f3824d9c41997fc7caa65cdd
source_sha: 626169a3d99e2dbaf37805f30ef04a2b912d535c
commands: bash tools/verify/ci-check.sh，日志 SHA-256 202b34131f61a19874d6765b947e41190d771ea588dbcc0acb74f5ac95dc75a2
exit: 0
scope: 37 项检查通过。默认跳过的 ARM64 PTY 对端用例另跑通过，独立日志 SHA-256 67d37235d49df15d46cb2c39b609e97b4e68956a28d18b0ece257ba74a70d12d
not_covered: 实际掉电、设备持久化时序、远端 CI
```

## 非空卷官方 OTA

在重装出的 c1193 系统部署第二版固件和匹配的 trial 适配代码，使用临时测试服务按池和数据集 GUID 导入已有 ZFS 卷。该服务先于确认服务挂载 /vol1。更新时卷有文件、可读写，未依赖 WebUI 已登记存储空间。主机只在官方页面确认一次，随后只读取状态与日志，没有重新入队、替换包或干预重启。

| 主机时间 | 观察结果 |
| --- | --- |
| 16:56:05 | WebUI 发起 1.2.1011 → 1.2.1202 更新 |
| 17:12:10 | 状态页显示 c1275 入队，卷记录与实际池及数据集 GUID 匹配 |
| 17:14:21–17:14:38 | 页面短时不可达后仍为 queued，未据此判定重启 |
| 17:18:19 | postupdate 正在配置 mdadm，GRUB 探测随后自行结束 |
| 17:21:16 | 管理连接中断，上一启动的暂存服务成功退出 |
| 17:22:41 | 状态页进入 checking |
| 17:23:05 | 状态页 confirmed，距点击约 27 分钟 |

相邻 journal 启动为原 c1193 和带匹配 umi.trial 的 c1275。日志只出现一次 c1275 的 Armed once。trim 1.2.1202，13 个外置模块与报告相符，dpkg 审计无输出，核心服务正常，WebUI 200，guard 为 idle，watchdog 为 inactive。两次启动的 Btrfs 设备统计五项均为零，根设备由 sdc34 变为 sda34。各 LUN 的 ioerr_cnt 前后分别为 0x24 和 0x1f，不能跨启动相减，未在两次内核日志筛查中发现块 I/O 错误。无法据此解释历史登记时的 EIO。

| 项目 | SHA-256 |
| --- | --- |
| 完整 Boot 分区，更新前后相同 | `bcfbfa2589936906308a1873b61d9e25057bd9919f15102519324f5c95dda283` |
| DTBO 分区，更新前后相同 | `ddeb27e95d213d4739178447b8bc33668add42988cef554de9f2b5da8dbddefd` |
| c1193 更新前 current 与更新后 previous | `c1e478dcfe91ef0602b7eed83f28be6ad82659486b28562fad9f6616a4739b4e` |
| c1275 current 和 confirmed | `b70d7b32a03768efcae2b1a39a85acc12c3b25378a704b4dc87b6c23306418ab` |
| c1275 Image | `9ba9d9073ee92aa26aa20b80a358ec184f95b0ee501d6b75260ec926ed1ffcac` |
| c1275 initramfs | `1c010268c40a2f8f9410637220cc49c65fe2fabeea761ade72768042c38eaf38` |

没有残留 trial、pending 或 requested。保留的 rolled-back 记录属于更新前的 c1193 挂起复测。两份测试文件连同目录及卷身份均与重装前一致。

```umi-evidence
level: L3
claim: 挂载非空 ZFS 卷后，官方 WebUI 首轮自动更新并确认 c1275，原 c1193 保留为 previous
result: PASS
date: 2026-12-29
environment: Windows 主机，USB NCM，测试 Wi-Fi，设备自带更新器
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-reinstall-ota-recovery
source_sha: 626169a3d99e2dbaf37805f30ef04a2b912d535c
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-recovery、fnOS 1.2.1011/c1193 至 1.2.1202/c1275
toolchain: GCC 13.3.0、Binutils 2.42、设备 GCC 12.2.0-14+deb12u1、GNU Make 4.3
config: 第二版菜单固件，适配代码见 source-ota.json，临时服务按现有卷 GUID 挂载
device: Xiaomi Mi 10 Umi
variant: CSOT，256 GB UFS
authorization: 2026-12-29 用户允许官方 OTA、重启、临时 SSH、测试 Wi-Fi 和原卷导入
artifact_sha256: 5e5c84aea3009f01c499ebea9306d94c429a987acf6a3ab17d06174995b4f84e
commands: 官方系统更新，观察确认状态，SSH 检查内核、软件包、挂载、模块、各槽清单、分区及文件
exit: 0
scope: 本次自动暖重启和健康确认，挂载依赖明确的临时服务
not_covered: 原厂自行发现未导入池、其他内核对、冷启动、物理断电、软件包回退、长期可靠性
```

## 去除临时服务后的存储恢复

在 c1275 上停止临时服务时，导出因卷忙返回失败。没有强制卸载。禁用并移除该服务和挂载脚本后正常重启，稳定槽 c1275 的命令行没有 umi.trial。WebUI 此时显示无存储空间，ZFS 仍列出可导入的原池。此前为了隔离测试一直使用 cachefile=none，系统上没有默认的导入缓存。

只按原池 GUID 导入，不自动挂载，核对数据集 GUID 后，在 WebUI 对唯一匹配的已有卷选择“去挂载”。显示挂载成功。为该池启用系统默认缓存，再正常重启。系统提供的 zfs-import-cache 和 zfs-mount 均为 active、退出码 0，临时服务为 not-found，/vol1 读写挂载，池健康。首次 WebUI 自动登录等待超时，随后重新登录成功，存储空间 1 显示正常。重装前、重装后、挂起回退后、升级后、原生重新挂载及再重启后的文件清单一致。收尾时 SSH 开关关闭、22 端口拒绝连接、WebUI 200，测试 Wi-Fi 已断开。

```umi-evidence
level: L3
claim: 手动导入原 ZFS 池、通过 WebUI 挂载并恢复系统缓存后，稳定槽自动挂载原卷且文件核对通过
result: PASS
date: 2026-12-29
environment: Windows、USB NCM、fnOS 1.2.1202、ZFS
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-reinstall-ota-recovery
source_sha: 626169a3d99e2dbaf37805f30ef04a2b912d535c
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-recovery、稳定槽 c1275
toolchain: GCC 13.3.0、Binutils 2.42、设备 GCC 12.2.0、GNU Make 4.3
config: 第二版菜单固件、已确认 c1275，未保留临时挂载服务
device: Xiaomi Mi 10 Umi
variant: CSOT，256 GB UFS
authorization: 2026-12-29 用户允许导入原卷、临时管理账号、专用测试目录和重启
artifact_sha256: 5e5c84aea3009f01c499ebea9306d94c429a987acf6a3ab17d06174995b4f84e
commands: 手动导入原池、WebUI 挂载、设置现有池的默认缓存、正常重启，核对 systemd、卷、文件和管理页面
exit: 0
scope: 已登记存储空间的暖重启，普通账号读取自己创建的文件，复核稳定槽和 previous 清单
not_covered: 全自动跨重装发现、任意账号权限恢复、网页下载、应用及容器数据恢复
```
