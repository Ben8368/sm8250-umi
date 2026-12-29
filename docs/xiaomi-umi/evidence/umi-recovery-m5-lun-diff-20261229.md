# M5 跨启动主 UFS LUN 差异定位

日期：2026-12-29，时间为 UTC+08:00。

范围：同一台 256 GB Umi CSOT 的主 UFS LUN。调查延续 [M5 首装与重装验收](umi-recovery-m5-hardware-20261229.md)，未再次安装或刷写。历史验收只保留区域总摘要，无法逐分区回查当时的变化。恢复正式 Recovery 发生在该验收的最后一次摘要采集之后，本次从新基线比较。

## Fastboot 对照

首个 7.3.11 诊断镜像获 Fastboot 接受，未枚举诊断串口。设备回到 fnOS 后，改用经原生启动验证的 7.3.10 内核和独立 RAM init。设备当前 DTBO 的全部 12 个索引通过兼容性检查。探针只读打开主盘，并校验主备 GPT 的合并摘要。没有挂载持久文件系统。随后通过探针进入 Fastboot，再次从 ABL 临时启动同一镜像。两次读取之间没有进入 U-Boot 的正常启动路径或 fnOS。

两次均读取 `userdata` 外的 186,059,325,440 字节。41 个范围包含实际 GPT 分区、分区间隙、保护 MBR 及主备 GPT，共 3,116 段。

| 读取 | 主 LUN 保护区 SHA-256 | `logfs` SHA-256 |
| --- | --- | --- |
| 15:22 基线 | `21d784671fd9ddbde976a5493ce8518b3481fa4b26cfe83116d421cfc42ff2da` | `5b6df1e12bd4403939a7620fe991538b608beafee86dcbc68ad2331df1b3d2b8` |
| 15:30 Fastboot 往返后 | `a864a15c068e0da84cbce8bbb844d57c46058e1603216a209ddc065bfc8f635a` | `0bf26fe400c4b6aa8e05ec4048e947b96deb291a27cfb9e866023253cb1938e7` |

唯一变化的范围为 GPT 第 13 分区 `logfs`。不同的两段分别覆盖 4 KiB LBA 4096–4111 和 4112–4127，即分区起始的 128 KiB。其余 40 个范围一致，包含第 35 分区 `primary` 的全部 174,247,116,800 字节。主备 GPT 合并摘要保持 `cb8e0e42c1cd7233b5ec4a8ebaf63c85dc152fc763feb581978b51c5c8269fbd`。另一轮只读取 `logfs` 时，在该分区前 128 KiB 内识别到 `UEFI Start`、`QcomCharger` 及 `Decompressing kernel image` 标记。这些观察复现了启动链日志变化。历史首装前后缺少 `logfs` 的独立摘要，未确认历史变化是否完全落在同一区域。

```umi-evidence
level: L3
claim: Umi CSOT 在 ABL 和 Fastboot 往返后可复现主 UFS LUN 保护区摘要变化，范围为 logfs
result: PASS
date: 2026-12-29
environment: Windows x64、Fastboot 37.0.4、USB ACM
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-debt-consolidation
source_sha: 0b6c274b025f547794fc177acb7c96a2ace8de47
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
profile: 7.3.10-csot-sm8250 原生内核与本地 ABL RAM 只读探针
toolchain: Go 1.26.2、Fastboot 37.0.4、pyserial 3.5
config: 原生 Boot SHA-256 为 d173b0533cff6fc1405b26327f4afac6f646df62a2554b4630b50f4d2ecb2097。本地探针 init 与分段读程序摘要分别为 368771d5f4532cdba9ca4de9f54251aced8060c54880c6df7bcf9af947c42991 和 480b54e3486ec608ed2a1caee7c7af57d75670a27f47c3927ece97516e693a25
device: Xiaomi Mi 10 (umi)
variant: CSOT，256 GB UFS
authorization: 2026-12-29 用户要求定位 M5 差异，授权真机启动并协助进入 Fastboot
artifact_sha256: 925c3e2833793d68125d65a7060ff0ac1d0fa36a4c350c2339464899bcdf2c65
commands: fastboot boot 临时启动，通过 USB ACM 执行 scan、fastboot、再次 scan，校验全部范围和比较逐段摘要
exit: 0
scope: 同一台手机的主 LUN、排除 userdata、一次直接 ABL RAM 到 Fastboot 再到 ABL RAM 的往返
not_covered: 原始首启的逐字节变化、其它五个 LUN 的本轮扫描、非空卷文件访问、物理掉电
```

基线与对照原始串口清单摘要分别为 `efc2a5f2d3c157e0645931c6774d062936afb0f945035e70582fa6d190d63f98` 和 `6c31f9a645d8e00f972afbe7f495659a44eab94238cfdf82d9a945705a1c6c43`，与探针源码和镜像一并留存于本地验收目录。

## 正常启动对照

Fastboot 对照之后，再经 ABL 临时启动探针，在正常启动前读出 `logfs` 的全部 2,048 个 4 KiB 扇区摘要。随后重启至现有 fnOS，ACM 报告 `6.18.18.c1193-trim` 和 Btrfs，WebUI 登录页返回 HTTP 200。通过实体键回到 Fastboot，再用同一探针读取分段摘要。期间未执行安装、刷写或数据卷文件测试。

两份逐扇区清单显示 `logfs` 有 11 个 4 KiB 扇区摘要变化，磁盘 LBA 为 4099、4151–4155 和 4167–4171。该区间包含进入 Fastboot 和再次临时启动探针的过程，因此无法把这 11 个扇区单独归因于 fnOS。

15:52 完成全范围复查，仍覆盖 186,059,325,440 字节、41 个范围、3,116 段。与 15:30 的 Fastboot 对照相比，只有 `logfs` 的 4 段 64 KiB 摘要变化，分别覆盖 LBA 4096–4111、4128–4143、4144–4159、4160–4175。该全范围比较还包含正常启动前用于采集逐扇区摘要的一次 ABL 往返。`primary` 全量 SHA-256 保持 `33de2a6294e688dd95626b90462d72307113d7d50d90fe0b2583ec12867c1c47`，主备 GPT 和其余范围一致。复查的主 LUN 保护区及 `logfs` SHA-256 分别为 `e388881c5aaa92fefd218ac8796b0332e3daefaec3eacdd73d784bb1e783b185` 和 `ead13326175afe1f58fef5ec8f18a79f64bbc0343ebac7afeafa703283e61bf6`。

探针确认 `recovery` 的镜像前缀与正式 Recovery 一致。仅在内存摘要输入中换回历史临时 Recovery 对应字节后，摘要为 `af07c33f9b0c943369e47fdb2e2ea72da941fdd8cc143905076f973518bfa870`，与历史的两个总摘要均不同。原始首装差异仍缺少分段证据。后续保留跨启动的分区摘要，并按每次离线写入的前后基线核定安装器写入范围。

```umi-evidence
level: L3
claim: 经现有 fnOS 正常启动及返回 Fastboot 后，主 UFS LUN 跨启动分段对照仅观察到 logfs 差异
result: PASS
date: 2026-12-29
environment: Windows x64、Fastboot 37.0.4、USB ACM 与 NCM
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-debt-consolidation
source_sha: 0b6c274b025f547794fc177acb7c96a2ace8de47
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
profile: 7.3.10-csot-sm8250 原生内核与本地 ABL RAM 只读探针。已安装 fnOS 为 c1193，身份见 M5 真机安装记录
toolchain: Go 1.26.2、Fastboot 37.0.4、pyserial 3.5
config: 复用 Fastboot 对照的原生内核与 DTB。本地探针 init 和分段读源码摘要分别为 0ca40e3fce2de132b8db75637e9841c1fba3ff01edd967c74d5857d6518c4ab6 和 62850bac3ef0d7888f978a46700a2400e17c10ab2ee0a9e7189c15e0e67a2c13
device: Xiaomi Mi 10 (umi)
variant: CSOT，256 GB UFS
authorization: 2026-12-29 用户要求定位 M5 差异，授权真机启动并协助进入 Fastboot
artifact_sha256: 332e730be139dbd4973e43ae8562e29295084e62f6d3e18c005f04949a7ea849
commands: fastboot boot 临时启动，串口读 logfs 和 scan，串口请求重启并检查 ACM 和 WebUI，通过实体键进入 Fastboot，主机验证读区覆盖和逐段、逐扇区差异
exit: 0
scope: 同一台手机的主 LUN、排除 userdata。含 ABL RAM 探针启动、正常启动 c1193 和返回 Fastboot
not_covered: 历史首装逐分区变化、单独的 fnOS 写入归因、其他五个 LUN 的本轮扫描、非空卷文件访问、物理掉电
```

本地留存的启动前 `logfs` 清单与启动后全量清单的文件摘要分别为 `94983e15db433cd5f2265ccc133f847756df243b2425f18a42704890f2576d26` 和 `fcc561434c29de53d9de2a0fd1731c9e700a6ea09ab9ebb07041ea1235abb8e2`。

15:53 从探针重启回 fnOS。ACM 启动摘要再次报告 `6.18.18.c1193-trim` 和 Btrfs，WebUI 登录页返回 HTTP 200。最终启动摘要文件的 SHA-256 为 `6006ff642f796602fa006954050554a561b343d8cce0e2fca0339df04e1ac6a5`。
