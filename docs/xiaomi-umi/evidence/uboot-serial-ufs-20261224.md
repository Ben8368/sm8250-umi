# Umi CSOT 的 U-Boot RAM 串口与 UFS 首次探测

2026-12-24，同一台 Xiaomi Mi 10 CSOT 两次从 ABL 通过 Fastboot 临时启动。
两版 USB ACM 均在 Windows COM5 返回 U-Boot 2027.01-rc5 和
`bootcmd=run serial_gadget`。首次探测无复位脚，第二次仅给 UFS 增加低有效
TLMM 180。两版 U-Boot 裸载荷 SHA-256 相同，均为
`e5a335eb4ed8b5f3734c992570971c8fad1d619bf0d5e819b949b9cf7e681aa1`。本机已缓存的 DTBO 每版 12 个条目均通过
`--protect-live`，未取得本轮设备上 DTBO 的读回摘要。

| 本地文件，位于 `out/umi-uboot-serial/` | SHA-256 |
| --- | --- |
| `umi-serial.img` | `e69a7fbf1c4be0df37bce22902789b9223fe4177873ead34211b058b172540ec` |
| `fastboot.log` | `e2798495a6cd6ae2c93f2ec97d1c2023e126bafb5c2fa43599717c492e5f7d76` |
| `serial.log` | `04882083649fd434771b6aaec5c5572b3922de4cf7c3ec06f5946ba500d72fb4` |
| `SHA256SUMS` | `044b720a9e4a271a120e75c832b0e534c73c006e73c6458704d8e557de29564f` |
| `reset/umi-serial.img` | `b19c98f44a577ca1a9adce36ff568913a0ca17882647a13cc0dc10732c4006f1` |
| `reset/fastboot.log` | `1d7bb6c36d3c123c88dc57f3f020591f2115106212745bc79cacb937ebe64444` |
| `reset/serial.log` | `e79ff64d76aab29b970c2d3714564ba9ded77e2e6af801fe789ecfee9b2e43f1` |
| `reset/SHA256SUMS` | `47cfc05f3f9eb06dc6a81faf0153840f99f13e9902b8e28df302f5ef0c789fc1` |

首版来自同一源码基线，复现时省略 [build.sh](../../../boot/loaders/u-boot/build.sh) 中追加 reset-gpios 的 DTS 块。第二版使用完整脚本。两轮均使用 Android v2 独立 DTB 和空 gzip ramdisk。Fastboot 两次发送和启动返回 OKAY。第二轮串口摘录如下。

```text
U-Boot 2027.01-rc5 (Jan 01 1970 - 00:00:00 +0000)
bootcmd=run serial_gadget
qcom-ufshcd ufshc@1d84000: link startup failed -6
qcom-ufshcd ufshc@1d84000: Host controller enable failed
uclass 23: blk
uclass 65: interconnect
reset-gpios = <0x00000047 0x000000b4 0x00000001>
phandle = <0x00000047>
```

第一轮首次初始化打印 `cannot get reset GPIO`，第二轮首次初始化该警告消失。
第二轮控制 FDT 中复位属性首个单元与 TLMM phandle 相同，后两项是 180 和 1。
两轮首次 `ufs init` 都在链路启动报 -6，随后 `scsi scan` 在同次启动重试报 -5。
第二轮重试再次出现复位 GPIO 警告。两轮 `scsi info` 和 `part list scsi 0`
均未返回设备或分区。第二轮 `dm uclass blk` 为空。

日志还出现两次互连源节点查询失败及 LDOA17、LDOA6 父电源查询失败。
[锁定源码](../../../boot/loaders/u-boot/source-lock.json) 的
`drivers/ufs/ufs-qcom.c` 尝试获取 ufs-ddr 和 cpu-ufs。
实际配置启用 SC7280、SM8650 互连驱动，缺少 SM8250 匹配。
应先观察首次 link startup 前的互连、供电和复位状态。当前证据无法归因到单个驱动或 SMMU。

```umi-evidence
level: L3
claim: Umi CSOT 经 ABL 临时启动 U-Boot 并通过 USB ACM 读回版本与启动命令
result: PASS
date: 2026-12-24
environment: Windows USB ACM COM5，Debian 12 交叉构建，Android boot v2
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-uboot-serial
source_sha: cfd44739c9562df90c68ab7012dea0b4343362a3
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: Umi CSOT serial diagnostic，TLMM 180 低有效
toolchain: aarch64-linux-gnu-gcc 12.2.0-14，GNU ld 2.40，dtc 1.6.1
config: 基线加本地探针补丁 658fe53a221719d2ce62410a4319658a1bfe1309905d77e4cdf256d0aa807b02，解析后配置 6d2a2fb8ec9fd50ccfb5b7bc63f1776dd345dd5eda7339b2e1d5cdd5209bd2db，DTB a5995ed456e15d553abb1ff97fad6e924b6ddd5f049946c12c58f098e551c9a4
device: Xiaomi Mi 10 (umi)
variant: CSOT
authorization: 本轮会话用户要求执行串口实验并两次确认 Fastboot 就绪
artifact_sha256: b19c98f44a577ca1a9adce36ff568913a0ca17882647a13cc0dc10732c4006f1
commands: fastboot boot out/umi-uboot-serial/reset/umi-serial.img；COM5 version、printenv bootcmd、fdt print
exit: 0
scope: Fastboot 退出 0，COM5 返回 U-Boot 版本、启动命令和设备树复位属性；基线与本地改动通过 SHA256SUMS 绑定
not_covered: UFS 枚举失败，未验证 GPT、物理 ESP、内核交接、持久启动、DMA 恢复
```

```umi-evidence
level: L3
claim: U-Boot 从 Umi 物理 UFS 枚举 SCSI 块设备并列出分区
result: FAIL
date: 2026-12-24
environment: 同上，第二版串口探针
artifact_sha256: b19c98f44a577ca1a9adce36ff568913a0ca17882647a13cc0dc10732c4006f1
commands: ufs init；scsi scan；scsi info；part list scsi 0；dm uclass blk
exit: NOT APPLICABLE: 串口未采集独立退出码，首次链路失败 -6，再次控制器使能失败 -5，块设备为空
scope: 两轮均止于初始化阶段
not_covered: 分区表读取与 ESP 启动
```

## 第三版互连与供电复测

2026-12-24，同一台 CSOT 设备。沿用第二版复位脚与串口环境，增加
[SM8250 UFS 互连路径](../../../boot/loaders/u-boot/sm8250-ufs.c)、
[PM8150L 电源和链路诊断](../../../boot/loaders/u-boot/ufs-icc.patch)。
本地输入和日志保存在 `out/umi-uboot-serial/icc-v3/`。
12 项本地 DTBO 均通过预检，主机回读镜像中的载荷、空 ramdisk 和最终 DTB 一致。

| 文件 | SHA-256 |
| --- | --- |
| `umi-serial.img` | `ea1a4c34d1eb2f9ed1cf0cc38fee0500c5b8fceebae07fc2ec496293c7ed6257` |
| `umi.dtb` | `a5995ed456e15d553abb1ff97fad6e924b6ddd5f049946c12c58f098e551c9a4` |
| `umi.config.resolved` | `6d2a2fb8ec9fd50ccfb5b7bc63f1776dd345dd5eda7339b2e1d5cdd5209bd2db` |
| `SHA256SUMS` | `1a5330b601a82b89bc5ce10159fba8364974369b15877a63e47ef87353661e5f` |
| `fastboot.log` | `a81ee49dddbedcb87f2abb383174eb753aebc35216b34045c40fa625dd931470` |
| `serial.log` | `e37a0a2f27442f3b2b2309bc6e146d45010a08ee9138d66982d16f2ccb8a5e88` |
| `umi-icc-v3.log` | `cf19911470bf782bd679a87231aa75e600f1ad40fa23d371993ab637dcdf4d4e` |

`fastboot boot` 返回 0，COM5 打开 ACM 后显示 `bootcmd=run serial_gadget`。
首次 `ufs init` 摘录如下。

```text
UFS ICC ufs-ddr peak=7643136 vote=0
UFS ICC cpu-ufs peak=819200 vote=0
UFS supply ldoa17 parent=bobc1
UFS supply ldoa6 parent=smpc8
UFS power vcc enable=0
UFS power vccq enable=0
UFS power vccq2 enable=0
qcom-ufshcd ufshc@1d84000: UFS HCS=00000008 IS=00000004 UICARG2=00000001
qcom-ufshcd ufshc@1d84000: ufshcd_link_startup: Device not present
qcom-ufshcd ufshc@1d84000: link startup failed -6
```

`dm uclass interconnect` 列出五个已探测的互连设备。上轮的源节点与父电源查询失败信息消失。
两条路径的请求返回 0，软件报告三路使能成功。随后查询的 BOB、S8C、L17A、L6A、S4A 均显示启用，
L17A 和 L6A 分别报告 2960000 和 1200000 µV，其余三路电压查询返回 -131。
RPMh 驱动将未知电压缓存初始化为 -ENOTRECOVERABLE。软件返回值不能替代实测电压或物理带宽。

HCS 的 bit 3 置位、bit 0 清零。命令接口就绪时控制器仍未检测到设备。
现场回读最后一条 UIC 命令为 0x16（DME_LINK_STARTUP），参数 2 低字节为 1。
锁定源码的 ufshcd_send_uic_cmd 将结果写回 argument2 后返回 0，
ufshcd_dme_link_startup 只转发函数返回值，随后设备存在位检查返回 -6。
`scsi info` 与 `dm uclass blk` 为空。保留首次失败现场，未重复扫描或读取分区表。
仍需核实 PHY、参考时钟、复位时序与 UIC 结果码。

```umi-evidence
level: L3
claim: Umi CSOT 在 U-Boot 串口中完成两条 UFS 互连投票调用、父电源解析及三项供电使能调用
result: PASS
date: 2026-12-24
environment: Debian 12 交叉编译，Windows COM5，U-Boot 2027.01-rc5
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-uboot-serial
source_sha: cfd44739c9562df90c68ab7012dea0b4343362a3
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: Umi CSOT RAM 串口第三版，TLMM 180，SM8250 UFS ICC，PM8150L BOB 与 SMPS8
toolchain: GCC 12.2.0，GNU ld 2.40，dtc 1.6.1
config: 基线加本地探针修改，源码与构建清单 1a5330b601a82b89bc5ce10159fba8364974369b15877a63e47ef87353661e5f，解析配置 6d2a2fb8ec9fd50ccfb5b7bc63f1776dd345dd5eda7339b2e1d5cdd5209bd2db
device: Xiaomi Mi 10 (umi)
variant: CSOT
authorization: 本轮用户要求临时复测并确认已进入 Fastboot
artifact_sha256: ea1a4c34d1eb2f9ed1cf0cc38fee0500c5b8fceebae07fc2ec496293c7ed6257
commands: fastboot boot out/umi-uboot-serial/icc-v3/umi-serial.img；COM5 ufs init、dm uclass interconnect、regulator status
exit: 0
scope: Fastboot 退出 0；两条 ICC 请求及三项使能调用独立记录返回 0，串口记录父电源绑定，完整初始化失败
not_covered: 硬件电压与吞吐实测、UFS 枚举、分区读取、ESP 和 DMA 交还
```

```umi-evidence
level: L3
claim: 第三版首次 UFS 链路启动后检测到物理设备
result: FAIL
date: 2026-12-24
environment: 同上，COM5 首次探测
artifact_sha256: ea1a4c34d1eb2f9ed1cf0cc38fee0500c5b8fceebae07fc2ec496293c7ed6257
commands: ufs init；scsi info；dm uclass blk
exit: NOT APPLICABLE: 串口命令未提供可靠独立退出码，日志记录 link startup failed -6，HCS=8，块设备为空
scope: UIC 启动与设备存在位
not_covered: 重复扫描、分区读取和 ESP 启动
```

## 第四版链路调查与构建

在第三版 U-Boot 的 COM5 提示符读取设备树和寄存器。本轮串口记录为
`out/umi-uboot-serial/link-v4/serial.log`，SHA-256 `a8cdebcf6ce2b4befbbdba68c62247db01dfefcce4255d9185e912de2d8ae77a`。

- PHY 的 `clock-names` 包含 `ref`、`ref_aux`、`qref`。锁定的 PHY 驱动仅获取前两项。
- GCC 的 `0x18c000` 为 `0x80000000`，门控使能位为 0。Linux 的 [SM8250 GCC](../../../boot/loaders/u-boot/linux-reference.json) 将该寄存器定义为 UFS 参考时钟。
- PHY PCS 启动、供电控制、软件复位分别读到 `1/1/0`，PCS 状态为 `0x43`。UFS CFG1 的 bit 26 已置位，UniPro RCG 配置读到 `0x00100103`。这些读数无法证明物理时钟频率。
- 上游 UIC 枚举把结果 1 定义为通用失败。之前未检查该结果，设备存在位仍为 0。复位脉冲和释放后等待在 U-Boot 与锁定 Linux 驱动中均为 10 µs，未测量物理波形。

[链路补丁](../../../boot/loaders/u-boot/ufs-link.patch)启用 `qref`，按固定 DT 约束请求 PHY 与 PLL 电源，修正 OPP 查找和 SM8250 UniPro 频率设置。补丁 SHA-256 `00a2752b044d43b9f0e85d2e4f57fa9d2f1d81aa1ba766b8e13297279c67640a`。同时记录复位调用和链路结果，传播主机复位与 PHY 初始化错误。

第四版最终构建位于 `out/umi-uboot-serial/link-v4b/`。12 项 DTBO 预检通过，镜像载荷、空 ramdisk 和 DTB 回读一致。额外的 [DTB 检查](../../../boot/loaders/u-boot/test-link.py)验证 PHY 时钟、两路固定电压约束与 UniPro OPP，三个错误夹具均被拒绝。

| 文件 | SHA-256 |
| --- | --- |
| `umi-serial.img` | `a1e8921657779eef0a3069f253b08778ed77daaea2fe9bafdace50f6e363cd9e` |
| `SHA256SUMS` | `916fce226eb60dcf04f4748a9ecb771b87d40a79c7c585da125c027469ba4261` |
| `umi-link-v4b.log` | `2b1c472b058fe0342ad423a12ee33f0c4b4235f52ab3036de6a3417aa5e47ad2` |
| `umi-link-v4b-test.log` | `5ade080427276c05d81550d24e0c6a5806960d33cb0e1d260d695c897178c4ac` |
| `test-link.py` | `816a06b51d8baabf2148213f0c011ca4d5ce9e03f34a44929281681de093569e` |

```umi-evidence
level: L3
claim: 第三版串口回读发现 UFS 参考时钟门控未使能
result: PASS
date: 2026-12-24
environment: Xiaomi Mi 10 CSOT，U-Boot USB ACM COM5
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-uboot-serial
source_sha: cfd44739c9562df90c68ab7012dea0b4343362a3
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: 第三版 RAM 串口探针
toolchain: GCC 12.2.0，GNU ld 2.40，dtc 1.6.1
config: 第三版构建清单见 icc-v3/SHA256SUMS
device: Xiaomi Mi 10 (umi)
variant: CSOT
authorization: 用户要求使用当前 COM5 现场排查
artifact_sha256: ea1a4c34d1eb2f9ed1cf0cc38fee0500c5b8fceebae07fc2ec496293c7ed6257
commands: COM5 fdt print PHY 节点；md.l 18c000 1；md.l 1d87c00 3；md.l 1d87d80 1；md.l 177084 2
exit: 0
scope: 串口命令返回读数，日志 SHA-256 a8cdebcf6ce2b4befbbdba68c62247db01dfefcce4255d9185e912de2d8ae77a
not_covered: 电压和时钟物理测量、链路成功、分区读取
```

```umi-evidence
level: L2
claim: 第四版 SM8250 UFS 链路诊断镜像完成交叉编译、回读及 DTB 检查
result: PASS
date: 2026-12-24
environment: Debian 12 构建机，Umi CSOT
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-uboot-serial
source_sha: cfd44739c9562df90c68ab7012dea0b4343362a3
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: RAM 串口第四版，源码基线加本地补丁，准确输入见清单
toolchain: GCC 12.2.0-14，GNU ld 2.40，dtc 1.6.1
config: SHA256SUMS 916fce226eb60dcf04f4748a9ecb771b87d40a79c7c585da125c027469ba4261
artifact_sha256: a1e8921657779eef0a3069f253b08778ed77daaea2fe9bafdace50f6e363cd9e
commands: build.sh 使用锁定归档、donor、DTBO；test-link.py 检查最终 DTB
exit: 0
scope: 12 项 DTBO 预检、镜像回读、三项负例通过
not_covered: 真机链路、物理电压、时钟频率、分区读取
```

## 第四版真机 UFS 枚举

本轮通过 Fastboot 临时启动 [第四版镜像](#第四版链路调查与构建)。COM5 首次
`ufs init` 返回 DME_LINK_STARTUP 结果 0，HCS 为 `0x0000000f`。两条互连请求、
三路控制器供电及两路 PHY 供电请求均返回 0。协商结果为 RX/TX Gear 3、双通道、
FAST MODE。GCC 参考时钟寄存器回读 `0x00000001`，PHY PCS 状态为
`0x43`，控制器 HCS 为 `0x0000010f`。

`scsi scan` 枚举 6 个 LUN。LUN 0 报告 62,201,856 个 4096 字节块。
`part list scsi 0` 列出 EFI 分区表的 35 项。上游分区解析器可在主表失败时
回退备表，本次输出无法区分所用副本，也未独立核对两份 GPT。

初始化出现一次 `invalid ref_clk setting = 0`。锁定源码中 SM8250 RPMh 时钟
匹配 stub，其频率查询返回未设置的缓存值 0。UFS 代码因此跳过
`bRefClkFreq` 查询和更新。链路与分区读取已成功，实际参考时钟频率仍未测量。
本轮未执行分区写入、ESP 启动或持久安装。

本地日志 `out/umi-uboot-serial/link-v4b/serial.log` 的 SHA-256 为
`cc748cca7374026444462e7a4e1c760a3332702162b733efaee9fd09420e2ab4`，`fastboot.log` 为 `c88273b8f9299c0b15a7f9642cd344c2a30fc7e2bced28ace28d09458c619b9f`。

```umi-evidence
level: L3
claim: 第四版 U-Boot 在 Umi CSOT 枚举物理 UFS 并列出 LUN 0 分区
result: PASS
date: 2026-12-24
environment: Windows Fastboot 与 COM5 USB ACM，U-Boot 2027.01-rc5
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-uboot-serial
source_sha: cfd44739c9562df90c68ab7012dea0b4343362a3
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: Umi CSOT RAM 串口第四版
toolchain: GCC 12.2.0-14，GNU ld 2.40，dtc 1.6.1
config: SHA256SUMS 916fce226eb60dcf04f4748a9ecb771b87d40a79c7c585da125c027469ba4261，含本地补丁与配置摘要
device: Xiaomi Mi 10 (umi)
variant: CSOT
authorization: 用户确认已 Fastboot 并要求复测
artifact_sha256: a1e8921657779eef0a3069f253b08778ed77daaea2fe9bafdace50f6e363cd9e
commands: fastboot boot umi-serial.img；COM5 version、printenv bootcmd、ufs init、scsi scan、scsi info、dm uclass blk、part list scsi 0
exit: NOT APPLICABLE: 串口无独立命令退出码，依据链路结果 0、六个 LUN 与 35 项分区输出；Fastboot 返回 0
scope: 串口日志 SHA-256 cc748cca7374026444462e7a4e1c760a3332702162b733efaee9fd09420e2ab4，Fastboot 日志 SHA-256 c88273b8f9299c0b15a7f9642cd344c2a30fc7e2bced28ace28d09458c619b9f
not_covered: 实测物理电压与参考频率、主备 GPT 独立校验、ESP 启动、DMA 交还、持久安装
```

## 物理分区只读调查与第五版构建

第四版在 COM5 列出六个 LUN 的 GPT。117 个分区的类型 GUID 均不等于
EFI System Partition GUID。使用 `fstype` 对全部 117 项执行只读类型探测，
识别出四个 FAT，随后用 `fatls` 读取根目录。LUN 0 的第 13 项及 LUN 4
的第 35、43、51 项均可列目录，根目录没有 `EFI` 子目录。U-Boot 命令使用
十六进制分区号，分别为 `0:d`、`4:23`、`4:2b`、`4:33`。
这些分区没有匹配项目的物理 ESP 条件。物理 ESP 访问验收因目标分区缺失而阻塞。
本次探测只识别 U-Boot 已启用的 FAT 与 ext4，未读取分区内文件内容。

调查日志与脚本留在 `out/umi-uboot-serial/esp-survey-v4b/`。

| 文件 | SHA-256 |
| --- | --- |
| `serial.log` | `b1b85b4062679d568583ad1ca2dbf1822915a2419fec0ca310747be1072045d5` |
| `fat-survey.log` | `0dbc26bb821eef067163ebaf0cdc0be63999a946fbca526eca1cd9ff2ec0c7e2` |
| `survey.ps1` | `9c582ed540f6680757e7f21ee0217b92df5e7c80d0f37b81dbb62df5cac281bb` |

第五版为 SM8250 启用 RPMh 时钟驱动的 CXO 标称频率查询，参考
[Linux 时钟描述](../../../boot/loaders/u-boot/linux-reference.json)中的二分频。
UFS 仅读取并比较 `bRefClkFreq`，不写该属性。配置关闭 FAT、ext4 和 SCSI
块写入。第五版构建在 `out/umi-uboot-serial/esp-v5/`。

| 文件 | SHA-256 |
| --- | --- |
| `umi-serial.img` | `81c15392319f1d583ba738d78fa06ed8d7dca708bb0533d695e0e7a273ebe4dd` |
| `SHA256SUMS` | `4f93f7e1c3d989858c79b72a51a402e4e5566496b923ce41c5a74e80fa21fc4d` |
| `umi-esp-v5.log` | `b2742edae2668fd03ecbeae7ce77b349435c8f57c9deb48051c3a32d0b737013` |
| `umi-esp-v5-test.log` | `5ade080427276c05d81550d24e0c6a5806960d33cb0e1d260d695c897178c4ac` |

```umi-evidence
level: L3
claim: 第四版 U-Boot 读取六个物理 LUN 的分区类型并列出四个 FAT 根目录
result: PASS
date: 2026-12-24
environment: Windows COM5 USB ACM，U-Boot 2027.01-rc5
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-uboot-serial
source_sha: cfd44739c9562df90c68ab7012dea0b4343362a3
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: Umi CSOT RAM 串口第四版
toolchain: GCC 12.2.0-14，GNU ld 2.40，dtc 1.6.1
config: 第四版 SHA256SUMS 916fce226eb60dcf04f4748a9ecb771b87d40a79c7c585da125c027469ba4261
device: Xiaomi Mi 10 (umi)
variant: CSOT
authorization: 用户要求验证物理 ESP 的只读访问
artifact_sha256: a1e8921657779eef0a3069f253b08778ed77daaea2fe9bafdace50f6e363cd9e
commands: COM5 part list scsi 0 至 5、fstype scsi、fatls scsi
exit: NOT APPLICABLE: 串口无独立退出码，117 次探测完成且四个 FAT 根目录均列出
scope: 无 EFI System 类型及 EFI 目录，日志摘要见上表
not_covered: 实际物理 ESP 访问被目标分区缺失阻塞，未验证 EFI 文件或启动
```

```umi-evidence
level: L2
claim: 第五版参考时钟与只读文件系统配置完成编译和镜像回读
result: PASS
date: 2026-12-24
environment: Debian 12 交叉构建机，Umi CSOT
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-uboot-serial
source_sha: cfd44739c9562df90c68ab7012dea0b4343362a3
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: Umi CSOT RAM 串口第五版
toolchain: GCC 12.2.0-14，GNU ld 2.40，dtc 1.6.1
config: SHA256SUMS 4f93f7e1c3d989858c79b72a51a402e4e5566496b923ce41c5a74e80fa21fc4d，含本地补丁与配置摘要
artifact_sha256: 81c15392319f1d583ba738d78fa06ed8d7dca708bb0533d695e0e7a273ebe4dd
commands: build.sh、test-link.py、Android v2 载荷与 DTB 回读、写入开关检查
exit: 0
scope: 12 项 DTBO 预检、三个 DTB 负例及镜像回读通过
not_covered: 第五版真机参考时钟查询、物理 ESP 与启动
```

## 第五版参考时钟与物理 FAT 复验

第五版通过 Fastboot 临时启动。COM5 首次 `ufs init` 的参考时钟检查输出为
`nominal=19200000 Hz host=0 device=0 (read only)`，两个 0 是 UFS
`bRefClkFreq` 的 19.2 MHz 编码。原来的 `invalid ref_clk setting` 告警消失。
DME_LINK_STARTUP 结果为 0，双通道 Gear 3 协商成功。频率为驱动标称值，未测量波形。

`scsi scan` 再次枚举 6 个 LUN。四个已识别的物理 FAT 分区均可列出根目录，
没有出现 `EFI` 子目录。结合第四版 GPT 类型调查，没有发现符合项目条件的
物理 ESP。ESP 文件读取仍需实际 ESP 目标。第五版关闭 FAT、ext4 和 SCSI
块写入，参考时钟检查只执行读取，未执行刷写或创建分区。

本地日志位于 `out/umi-uboot-serial/esp-v5/`。

| 文件 | SHA-256 |
| --- | --- |
| `serial.log` | `3998db63146b65ca53a2e34ff1ee53bd00f6cecb9f3e5d601c90fe8b8dc36ecc` |
| `fastboot.log` | `aacc4fcea7d103707172d913ea768113a77aab22a0f59f1f12990b177cd8a37b` |

```umi-evidence
level: L3
claim: 第五版在 Umi CSOT 上完成参考时钟只读比较并读取四个物理 FAT 根目录
result: PASS
date: 2026-12-24
environment: Windows Fastboot 与 COM5 USB ACM，U-Boot 2027.01-rc5
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-uboot-serial
source_sha: cfd44739c9562df90c68ab7012dea0b4343362a3
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: Umi CSOT RAM 串口第五版，文件系统只读
toolchain: GCC 12.2.0-14，GNU ld 2.40，dtc 1.6.1
config: SHA256SUMS 4f93f7e1c3d989858c79b72a51a402e4e5566496b923ce41c5a74e80fa21fc4d，含本地补丁与配置摘要
device: Xiaomi Mi 10 (umi)
variant: CSOT
authorization: 用户要求修复告警与只读访问，并确认已 Fastboot
artifact_sha256: 81c15392319f1d583ba738d78fa06ed8d7dca708bb0533d695e0e7a273ebe4dd
commands: fastboot boot umi-serial.img；COM5 ufs init、scsi scan、fstype scsi、fatls scsi
exit: NOT APPLICABLE: 串口无独立退出码，参考时钟编码一致、6 个 LUN 与四个 FAT 根目录均有输出；Fastboot 返回 0
scope: 串口日志 SHA-256 3998db63146b65ca53a2e34ff1ee53bd00f6cecb9f3e5d601c90fe8b8dc36ecc，Fastboot 日志 SHA-256 aacc4fcea7d103707172d913ea768113a77aab22a0f59f1f12990b177cd8a37b
not_covered: 物理 ESP 文件读取因未发现目标 ESP 而阻塞，未验证 ESP 启动、持久安装或物理时钟频率
```
