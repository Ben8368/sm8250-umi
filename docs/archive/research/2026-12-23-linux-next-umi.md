# linux-next 驱动审计与 Umi 7.3.10 回移

日期：2026-12-23

范围：核对附件所列候选的上游提交与 Umi 启用路径，选择首批补丁并在主机验证。

## 上游与目标

2026-12-23，kernel.org 与 kernel.googlesource.com 均公布 `next-20261221` 为最新的 `next-*` 标签。kernel.org 的 `master` 指向同一提交 `742bc5bf1c12d4ca86de3d45fc3347781332dd54`，注解标签对象是 `da58f0caf497f17db1ef075a89cf22f6f66499dd`。快照的 Makefile 版本为 7.4.0，合并日志列有 v7.5 子系统队列。正式 `v7.4` 于 2026-12-20 发布，解引用提交为 `87b69755cfd30f028f8f8822a7f1ea88036f7d88`。[linux-next 标签](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/tag/?h=next-20261221) · [Linux v7.4 标签](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tag/?h=v7.4)

回移目标是 Linux Stable `v7.3.10`（`ea5adf2e9e933a41805de530979d773340ee0cc0`）与 Umi 项目此轮基点 `5a972f9dfa4135437b9b201ccdcb1333ebb1cb52`。项目保留 6.18.y 和 7.3.y 的现有选源。快照只用于审计和取得补丁。

## 首批回移

| 子系统 | 确认的修复 | 上游提交 |
| --- | --- | --- |
| CSOT DSI 6G | 保存分配时返回的 TX IOVA，DCS 命令发送复用这次 pin | [7026f9d39493](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=7026f9d394938e152735683f6670f00b18ce86ee) |
| MSM fbdev | 配对 framebuffer 的 VMA 引用与 BO pin，覆盖销毁及 probe 出错路径 | [c08e61684c8f](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=c08e61684c8f977d0c4e3ca4539b221bddebdace)、[8b928c37949a](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=8b928c37949aa05c1fba82d9950ce0be731dfae6) |
| Adreno 650 | 在 A650 使用的保护表追加上游 GMU 寄存器范围 | [48fd2742c93b](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=48fd2742c93b5dffb3803c0ede7df81e4417f0d1) |
| Iris | 传递正确的 PAS ID，平衡 HFI runtime PM 引用，检查时间戳索引，并在 VPU 上电失败后释放 OPP 约束 | [0c2909489d47](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=0c2909489d47116e222fba5aa1c82984bb1bdac5)、[bb4e2b75d529](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=bb4e2b75d529e0b2b73834bc74d4a570aa6e59c6)、[086c6d3d2b4b](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=086c6d3d2b4b168cd49a1f6484928051b556b2f3)、[e405aaeb036f](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=e405aaeb036fa9f14ef06b02e702158b88ac634a) |
| TCPM | 端口重置时清除整个 PPS 状态，Ra/Open 时重启 DRP toggling。Umi 的 Qualcomm PMIC 驱动提供 `start_toggling` 回调，上游的卡死复现针对 TCPCI 控制器 | [7acd7454a85c](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=7acd7454a85cb00952d958c9bb6a966496b54647)、[e99b7c4bfe37](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=e99b7c4bfe3791ebc5e5c7557aff55f6dbb79177) |

[补丁清单](../../../platforms/qualcomm/sm8250/kernel/patches/sm8250-7.3/upstream-drivers.series)锁定九个补丁的实际字节。fbdev 两个提交按上游顺序应用后生成一个合并 diff。其他八个补丁保留上游 diff 和作者记录。预检验证全部 SHA-256，应用使用 Git 严格上下文，反向检查识别已存在补丁，冲突终止构建。逐项结果写入 `armbian-patches.tsv`。

第一次构建把 DSI 回移放在板级暂存前，触发了原始 `dsi_host.c` 的 SHA-256 校验。应用入口随后移到板级暂存之后和最终源码摘要生成之前，继续由原有暂存器核验未修改的 Linux 基线，并对叠加本地 DSI、TCPM 补丁后的树应用回移。

## 其余主要候选

| 子系统 | 核对结果 |
| --- | --- |
| DPU / UBWC / 时钟 | Linux-next 有 layout 校验、DPU plane size 调整、单 slice DSC 和 SM8250 MDP clock 修复。CSOT 面板当前配置 `slice_count = 2`。UBWC 布局与显示时钟留待独立验证。[UBWC 校验](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=5bdd4ddf756506d0837c6db2f46dee625775bf1e) · [DPU plane size](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=73cd3af2422dfda59c08b713a17653cbc9692e6d) · [单 slice DSC](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=00a92c1086d083ae5d90de34b4c2e1565845608b) · [MDP 时钟](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=da435413e63682318f38651c436d2e95eb39008e) |
| UFS | `v7.3.10` 已含 AH8 错误检查顺序、clock scaling 死锁修复及 W-LUN resume 失败时的 clock-gating hold。早期 link recovery 与 saved errors 两个新补丁对本地基线存在上下文冲突，留待逐函数重基。[Stable AH8](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/commit/?id=84c248200c188a39c5d2d004ac055f9704f72372) · [Stable clock scaling](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/commit/?id=c378d4fdb6c7244c3458af886e2bab61f8f56d13) · [Stable W-LUN](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/commit/?id=ad8b975350e2d39559a50d650f3e9d0751a1e6ed) · [early recovery](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=7693e76c9f8b7e1dc3a6ac544be97ee6b33e3050) · [saved errors](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=e043bf8fa65e5de1c62996a5a2fd018721dd7fd1) |
| Iris / Venus | 通用 PAS 内存保护切换、Iris 会话上限撤回，以及 Venus EOS 和 seek 修复都有上游提交。内存保护切换涉及 PAS 接口，Venus 需要在 6.18 路径分别验证。[PAS](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=887d0e4f8a9d52c734fe8bcee2c72005870254b4) · [Iris 会话限制撤回](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=2da513b37dda3fa8ae0ebf0a321a0bba82a75bb0) · [Venus EOS](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=0cafce97b45dd00760150ae31eefbd4a3c491145) · [Venus seek](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=0fe422727266b6b32175b2d7eff29f43bbcc9d9c) |
| 蓝牙 / PCIe | QCA IBS 关机状态、serdev 收包与 teardown 串行化、Qualcomm PCIe shutdown 均有上游提交。QCA 更改与同批结构重构相邻，PCIe 关机还依赖 DWC 处理。真机回归需覆盖配对、短间隔重启及 PCIe 关机顺序。[IBS](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=7e01671593856441ec79d674ff9126aeac8f0345) · [serdev](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=54334774f6fa5cd6ccf851db93acd5d60b801a88) · [Qualcomm PCIe](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=84b8d44c17e8110e866db6e8069870ad3d26c0cf) · [DWC L2](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=68b0b7f5b9280e313308a7ed140425c3d44883f8) |
| QCA6390 板级数据 | Elish 新增属性的准确名称是 `swctrl-gpios`，使用 GPIO 124。Umi 候选的最终 DTB 中有 `wlan-enable-gpios` 和 `bt-enable-gpios`，缺少 `swctrl-gpios`。Elish 接线不能据此套用到 Umi。[Elish DTS](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=0c94ac2a1d70691e7ae1c815e8593712891d9186) |
| SDX55M / FastRPC | 512 ring 改的是通用 Qualcomm MHI 表，Umi flashless modem 使用自己的 128-entry `IP_HW0` UL/DL 表，需单独评估数据 ring 与事件 ring。原生 `csot` 的最终 DTB 将 ADSP remoteproc 设置为 `disabled`，其 FastRPC heap 是 `reusable` DMA pool。需在启用 ADSP 的 profile 中评估上游 `no-map` 与 identity mapping 的组合。[MHI](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=64c9db035277c424fdf8669e49c46c1225d8fd4a) · [FastRPC 映射](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=5bdab8e3f7651c5b2b0ecb0b20b75c4dadc82763) · [SM8250 no-map](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/commit/?id=c5e78d1c30a53ca7130223c2c742c8840a8c9970) |
| 音频 / 触摸 / GENI | MI2S 32-bit slot 通过 DT 属性选择。上游 STM FTS 的事件解析可作本地 `umi-st-fts` 的参考。GENI GPI stale pointer 与 linked TRE 的修复已找到，需与本地 NACK 补丁及触摸和 NFC 实际路径一并验证。[MI2S](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=a31ce44872ab403c90dbcdd26b82a27ad79c1dbd) · [STM FTS](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=88ed9e44c25fcea40f6607b00b2c4194407b8028) · [GENI](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=fb6463e1e9cf672f99a6b4ea5d300d45121b1fc6) · [GPI](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=f7d9c8c1bd779dadb8ea5e6225a5ed2c301abdb2) |
| USB / Gadget | 核实 DWC3 Qualcomm 的空 HCD 检查和 host L2 条件，以及 NCM 的最小帧和 NTB tailroom 检查。需覆盖 Umi 的 gadget NCM 与 USB host 切换。[DWC3 HCD](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=d68a0893209244d922ce77d911a7a54b5ddf2abd) · [DWC3 L2](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=b39754cc01e9afb9a1f3725c5e6a455584f35725) · [NCM 帧](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=09608fe92c10d1322785e55aa9487e30481160a0) · [NTB tailroom](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=9a91856260ef875dd36f103634ef699de3624bae) |
| fnOS 存储 / MM | Btrfs 异步 checksum、exFAT direct write 与 mmap 串行化、MGLRU 记账更改均有上游提交。Btrfs 与 TRIM 兼容栈、exFAT 与既有板级调整需各自回归，MGLRU 延后至有负载对照时评估。[Btrfs](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=61fbb9241f2d2ff3bfed7370bc5f97ebb2126e96) · [exFAT](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/commit/?id=997e074d69b136a5abd4b44add5f156a3c8b7e9b) · [MGLRU](https://git.kernel.org/pub/scm/linux/kernel/git/next/linux-next.git/log/mm/vmscan.c?h=next-20261221) |

## 主机验证

原生 CSOT 构建的最终配置启用内建 DRM MSM、MSM fbdev、DSI、TCPM 和 Qualcomm PMIC Type-C，Iris 为模块。用于 ABL 的 DTB 保留 Type-C `power-role = "dual"`。九个补丁在本地显示和充电暂存后均为 `applied`，外部和工作目录中的补丁清单字节一致。对已暂存树重放，九项均记录 `already-present`。损坏清单最后一个补丁的字节后，摘要预检在访问 Linux 工作树和写清单前拒绝。仓库检查及 WSL 的 `ci-check.sh` 返回 0。

原生 `csot` 构建返回 0，生成 ARM64 `Image`、ABL DTB 和 624 个内核模块。产物清单和暂存源码清单复核通过。DTB SHA-256 为 `5f33936e9ced9a553e00db32e27b276061cd4ccef8c5c143bc7a5a194ad2ef26`。Iris 模块 SHA-256 为 `bc27b682d423c5fce350159f74b2f5be401a9b882688ad592afd2cd5a342a656`，vermagic 为 `7.3.10-csot-sm8250 SMP preempt mod_unload aarch64`。

构建使用未提交的本地候选。`source_sha` 标识项目基点，实际构建树为 `dcd120d900197bbc8b4bd9ec060cef5bc34d8159`，包括九个补丁、清单和应用入口。可重放的源码 diff SHA-256 为 `5e125c2130ecc0c7cb85b0352cd3ba32fc287adc8a8ed351be16b27577ef114a`。Linux 暂存源码清单 SHA-256 为 `282d5e6b79033d6c6d04392c18a4c530c8a056044e5eba64c8da563a00b31297`。

```umi-evidence
level: L2
claim: 本地 7.3.10 原生 CSOT 回移候选的 ARM64 Image、DTB 和模块构建
result: PASS
date: 2026-12-23
environment: WSL2 Ubuntu 24.04，16 个并行构建任务
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-upstream-driver-fixes
source_sha: 5a972f9dfa4135437b9b201ccdcb1333ebb1cb52
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
profile: csot
toolchain: AArch64 GCC 13.3.0，GNU binutils 2.42，Make 4.3，DTC 1.7.0，pahole 1.25
config: 原生 CSOT 90 Hz，最终 .config SHA-256 61fefec177248ac458306974db8838136c4b6fd5d0b427fe1aa12894a51c1392
artifact_sha256: a2423645f74dd43bd32a09891a5447d38a006092d011fa476c27a25e0569d276
commands: bash tools/build/ci-build.sh csot "$work"，使用 UMI_LINUX_PIN、KERNEL_BUNDLE 和本地已锁定 donor
exit: 0
scope: 绑定前述本地构建树，覆盖九个补丁暂存、Image 与 624 个内核模块编译、ABL DTB 生成和产物摘要复核
not_covered: 内核分发包、fnOS 镜像、OTA、其他 profile 和 Umi 真机运行
```
