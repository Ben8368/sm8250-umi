# Umi Recovery M5 真机安装验收

日期：2026-12-29。范围：一台 256 GB Xiaomi Mi 10 Umi CSOT 的内置 UFS 安装、USB 停传恢复及受保护区域比较。时间为 UTC+08:00。实现和主机回归见[前一轮记录](umi-recovery-m5-20261229.md)。

## 输入与范围

用户授权真机启动、刷写及系统分区覆盖，并确认无需备份。本轮将 64 GiB `userdata` 上的原 c1275 系统替换为 c1193。独立 ZFS 数据分区位于 `userdata` 之外，未初始化或格式化。

| 输入 | SHA-256 |
| --- | --- |
| 1.2.1011 锁定 ISO 派生的 c1193 系统镜像，10,860,101,632 字节 | `6fe9c24964be086288e5ade0abdfe3f6aeec3b25c1e391608f4f62e3a4ffa988` |
| M5 ARM64 安装器 | `22b3010abf0d61be89413e32baf4cda54e32772600b15d865c5397f59c922ffa` |
| 临时 Recovery 载荷 | `4990885eb5160a7ea15665a664ecc3211c11e41d3b72000c1e1945e058bb13d2` |
| 配套临时串口固件 | `48de6bf9793482d4d2aa8a9f03289eab63effdd7c51eb113857655121f7d02ee` |
| 常规配套 Recovery 载荷 | `ac7fbf370f88500a9d595c63b3ca7d0d9eebbaac4f7e1147899808a3f4215e74` |
| 常规菜单固件 | `e3e4f320c4dcb6eb2881790c9431e283fdeb469458516c347e86bef757e74f8d` |

临时载荷包含同一 M5 安装器和仅用于验收的离线诊断工具。诊断从块设备读取并在手机端计算摘要。主 LUN 扫描覆盖 `userdata` 之外的 186,059,325,440 字节，包含主备 GPT、独立数据分区和其余分区。其他五个 LUN 全量读取。所有比较均在 Recovery 运行、未启用 fnOS 用户态时进行。发布构建不包含此诊断工具。

## USB 停传与首次安装

14:36，安装器识别目标后接收前 8 MiB，随后主机停止发送。约 30 秒后，Recovery 报告系统安装未完成并返回菜单。另行读回偏移 64 KiB 和 64 MiB 的两个超级块扇区，均为全零。未执行整机断电。

恢复后重发完整镜像。14:41，安装器在全量读回及校验后返回 `DONE`，两份已提交的超级块经独立读回也与源镜像一致。14:46，六个 UFS 摘要与写入前逐项相同，两份 GPT 的合并 SHA-256 始终为 `cb8e0e42c1cd7233b5ec4a8ebaf63c85dc152fc763feb581978b51c5c8269fbd`。

14:47，从常规固件的默认引导路径进入新系统。NCM 状态页报告 `6.18.18.c1193-trim`，WebUI 返回 HTTP 200，ACM 的完整启动摘要报告 c1193 和 Btrfs。WebUI 只验证首启服务可达，未创建管理员、重新导入独立卷或测试文件访问。

```umi-evidence
level: L3
claim: Umi CSOT 停止 USB 传输后可重试完整安装，并启动 c1193，受保护的 UFS 区域保持原样
result: PASS
date: 2026-12-29
environment: Windows x64、Fastboot、USB ACM、USB NCM
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-debt-consolidation
source_sha: 9e63edda90e83de7712f4c31904df34755e291bb
linux_sha: 5e357b17c0c27529e0b1b9f1cf9abac3050b4d6f
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: Recovery 7.3.11-csot-sm8250 / efi-recovery-serial / efi-recovery
toolchain: ARM64 交叉编译 GCC 13.3.0、Binutils 2.42、DTC 1.7.0，验收工具 Go 1.26.2、Python 3.14
config: Linux 配置 SHA-256 e241cd8ce2a76cace0ef2c0cc587b40181665ce0941c0ed78b167897623ef42a，临时 Recovery 载荷及固件身份见上表
device: Xiaomi Mi 10 (umi)
variant: CSOT，256 GB UFS
authorization: 2026-12-29 本轮用户授权真机启动和刷写，确认覆盖系统分区无需备份
artifact_sha256: 6fe9c24964be086288e5ade0abdfe3f6aeec3b25c1e391608f4f62e3a4ffa988
commands: Fastboot 刷入临时 Recovery 并启动配套串口固件；通过 send-install.py 协议停传和重试；核对受保护区域、ACM 摘要及 WebUI
exit: 0
scope: 主机停传模拟、两个超级块无效、完整重试与读回、主备 GPT 和其他区域保全、安装后首次启动
not_covered: 物理掉电或冷启动、真机菜单人工点选、数据文件跨重装访问、官方 OTA
```

## 重装前的跨启动对照

14:49，在已完成首启的系统上通过按键进入 Fastboot，再从串口固件进入相同的临时 Recovery。14:54 完成本轮写入前的全量摘要。五个小 LUN 与首装基线一致。主 LUN 在首启、运行和再次进入 Recovery 的间隔内，受保护范围的 SHA-256 从 `77945620b3b1d981657b0c6818d6898512a5f72569bdedc9de8e38915cac0ea4` 变为 `2198aa78383072fecc6124e7bfebba85c6cbc5dc0d0172334cb06be4bbc2d3b1`。合并 GPT 摘要未变。整段摘要无法定位差异属于哪个分区，因此安装器写入的影响按各轮离线前后基线分别判断，跨启动的数据分区内容及文件访问仍需单独验证。

## 重装、恢复配套 Recovery 和再次启动

14:59，重装的全量读回通过，安装器返回 `DONE`。另行读回两份超级块，与源镜像相同。15:04，六份区域摘要均与重装前的新基线一致。两个安装阶段分别保存了前后 JSON 清单，同阶段的清单文件摘要也完全相同。

| 离线写入阶段 | 写入前后各自相同的六区清单 SHA-256 |
| --- | --- |
| 停传与完整首装重试 | `293c60c943d8d445a2b3750b205cc12dcc62a0f5ad02d7e0cf54f4514ad78dcd` |
| 重装 | `8c52df4de0bba08ed9cbc40e5d66f2e67ec5cf5895cd604bbdfa430c376194d4` |

重装的离线比较结束后，从诊断 Recovery 请求进入 Fastboot，将常规配套载荷刷回 `recovery`。Fastboot 探测 `super` 返回 `unknown command`，指定分区的发送、写入和随后的重启均成功，退出码为 0。`boot` 保持常规菜单固件。15:05，ACM 和 WebUI 再次分别确认 c1193、Btrfs 与 HTTP 200。设备留在经验证的 c1193 系统。

```umi-evidence
level: L3
claim: 一台 Umi CSOT 重装 c1193 后可再次启动，重装写入期间 UFS 受保护区域保持原样
result: PASS
date: 2026-12-29
environment: Windows x64、Fastboot、USB ACM、USB NCM
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-debt-consolidation
source_sha: 9e63edda90e83de7712f4c31904df34755e291bb
linux_sha: 5e357b17c0c27529e0b1b9f1cf9abac3050b4d6f
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: Recovery 7.3.11-csot-sm8250 / efi-recovery-serial / efi-recovery
toolchain: ARM64 交叉编译 GCC 13.3.0、Binutils 2.42、DTC 1.7.0，验收工具 Go 1.26.2、Python 3.14
config: 与首装相同的临时 Recovery 和菜单固件，重装后刷回上表所列的常规 Recovery
device: Xiaomi Mi 10 (umi)
variant: CSOT，256 GB UFS
authorization: 2026-12-29 本轮用户授权真机启动与刷写，并协助再次进入 Fastboot
artifact_sha256: 6fe9c24964be086288e5ade0abdfe3f6aeec3b25c1e391608f4f62e3a4ffa988
commands: 启动临时串口固件，离线读取六个 UFS 区域，使用 send-install.py 协议重装和读回，复查六区，刷回常规 Recovery 并重启
exit: 0
scope: 在已完成首启的系统上重装，完整镜像及两个超级块读回，重装写入前后六区比较，配套固件下再次启动
not_covered: 跨启动主 LUN 差异的分区定位、数据文件跨重装访问、物理掉电、冷启动、人工菜单选择、官方 OTA
```

原始主机操作日志的 SHA-256 为 `3d4d5c15577252b61330dd88ff18e1998aa2a6501a0773cf6bf025b985368259`。ACM 协议文本日志的 SHA-256 为 `41c768d35fd3205930a4104794af035ef7308ab7aedf590f2ef177e75b843a36`。原件保留在私有验收目录。
