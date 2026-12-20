# Linux 7.3.10 fnOS 补丁栈拆分与精简评估

日期：2026-12-20。范围：原生 CSOT 90 Hz 开发内核的主机验证及独立精简候选试验。前次[累积移植记录](../kernel-7.3-fnos-20261219/README.md)保留原样。

## 拆分与等价性

- 项目基线提交 `28c9892705e824d746d612918617c7b378aff5cd`，待提交的实测项目源码 Git tree 为 `493fcd59678f5381ae68b8745763b73538f2af5c`（Windows 与 Linux 构建机一致，未生成发布提交；后续仅补充补丁末尾上下文的 Git 空白检查属性及记录文档）。
- Linux v7.3.10 `ea5adf2e9e933a41805de530979d773340ee0cc0` 上，原 21,689 行补丁与按完整文件差异拆出的 16 个补丁分别应用到独立 Git index，所得完整 Linux tree 均为 `dabeb1bfdefab67a4b406b3fed5fdee8f21cc147`。原始来源清单 113 项完整保留。
- 实际 7.3 应用入口在独立基线及前次开发构建暂存树中均应用成功，输出 129 行来源与补丁记录。Linux 合成夹具验证后段上下文冲突和摘要不匹配时，前段补丁不落盘。
- 在前次构建机磁盘的独立 overlay 中反向撤销原补丁并重放新序列。全部暂存源码清单逐字节一致。确认字节一致后恢复未变的非 C 依赖文件时间戳，重编译原补丁影响的 C 翻译单元、原生 Image、DTB 目标及模块；最终 `.config` 逐字节一致。OpenZFS 2.4.5 使用同一源码及对象路径增量构建。
- Linux `ci-check.sh` 退出 0，使用前次 CPython 3.11.14 `tarfile` 兼容模块；Windows 治理与仓库检查退出 0，主机 Python 验证 108 项（12 项跳过）。NAS 模块包检查退出 0，628 个模块的 vermagic 均为 `7.3.10-csot-sm8250 SMP preempt mod_unload aarch64`。

## 精简候选（隔离试验）

| 候选补丁 | 当前原生配置及变更范围 |
| --- | --- |
| 0013 event-report / ATA | `EVENT_REPORT`、`ATA_FORCE_MANAGE_RESTART` 未启用；保留通用 ATA、ACPI ATA 与 drivetemp 的配置需求 |
| 0014 bonding | `BONDING` 未启用；扩展涉及不同速率链路聚合和加权轮转 |
| 0015 ACPI / PCI 日志 | ACPI 已启用；该补丁修改特定 BIOS 错误及 PCI fixup 日志输出 |

从独立候选源码树反向应用上述三个补丁（1,456 补丁行、1,069 增删行、22 文件）。其余 214 个暂存源码文件摘要均一致。`olddefconfig` 仅删除 `EVENT_REPORT` 和 `ATA_FORCE_MANAGE_RESTART` 两项原本禁用的私有符号。`libata-scsi.o`、`uterror.o`、PCI `quirks.o`、`rtnetlink.o` 分别编译成功。候选未进行完整内核链接、NAS 模块打包或真机运行。

对锁定的 ARM64 fnOS 1.2.1011 `trimfs.tgz`（SHA-256 `a4b69d44356f024bb60bbc951f65ba7999f81bf329ee1c0c25ed6626dfdc8390`）只读扫描 10,639 个可执行文件及配置类常规文件。未匹配 `/sys/kernel/event_report`、`event_report/events`、`ad_mixed_speed`、`ad_packet_wrr`、`bonding/fn_mode`、`ATA_FORCE_MANAGE_RESTART` 的字面字符串。数字 netlink 协议、动态访问与用户态运行时依赖未验证。当前拆分栈保留这三个补丁，待原生 7.3 真机及存储回归后再独立决定省略项。

## 输入与产物摘要

| 项目 | SHA-256 |
| --- | --- |
| 16 项 `series` | `27f27704c37daa6016894bf6706a5402b7674c558815c12c061938e360f64150` |
| `trim-patches.tsv` | `517f76b4ac8075a1f4fa8c4638e83be998f1d22070de69576736d1804470fd77` |
| 完整暂存源码清单 | `de85f752f55985b396de22d0ffa746e2598d69f033cede74b9676eea249d3315` |
| 原生 `.config` | `ba7ea232bc7fe8308f4486f49c4241a0f582910bafa4c0fdbd014af2c8d1bbd2` |
| Image | `96cfd7a9e159406f89ac978d79512fabb6a8319b8ef3441bfb63dc7b21473fd4` |
| ABL DTB | `beeede2131d52dfd2f6085c7a93f3d33203e2423ed1aee52d8205bcedf32c308` |
| Module.symvers | `b9a86397da3d5cebf89ebf86e013959a21f67a5a935cc9721d2656a56c29c31f` |
| NAS 开发审计包 | `8489f06eda97369486d7fb0eb52ba1fb8113f38db7bbd209428527cf45f34be5` |
| 精简候选 `.config` | `1fae217965e01bc66567d9485712644eb8a1e541fb5e3faafd93147e80fd0857` |
| 精简候选对象摘要清单 | `b0760bdcc3e6733e3fd40e8c970f51f196ccf11ac15b43a28d49defd6a9ec730` |

原始记录、首轮模块安装 PATH 失败与重试日志、审计包及候选对象清单保留在本地 Git 忽略的 `out/fnos73/series-validation-evidence`。用户态扫描的结果为 `out/fnos73/series-userland-interface-scan.json`。增量构建的 Image 与前次产物摘要不同；内核暂存源码与配置等价性由上述独立清单证明，未进行字节可复现构建测试。

```umi-evidence
level: L2
claim: fnOS 7.3.10 拆分补丁栈原生内核增量编译与 NAS 开发审计包检查
result: PASS
date: 2026-12-20
environment: Debian 12.15 x86-64 QEMU/WHPX 虚拟机构建，使用前次构建对象及独立 overlay
origin: local
repository: Ben8368/sm8250-umi
branch: codex/fnos-7.3-patch-series
source_sha: 493fcd59678f5381ae68b8745763b73538f2af5c
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
profile: csot-90 原生开发构建
toolchain: GCC 12.2.0、GNU ld 2.40、GNU Make 4.3、DTC 1.6.1、pahole 1.24
config: 原生配置 SHA-256 ba7ea232bc7fe8308f4486f49c4241a0f582910bafa4c0fdbd014af2c8d1bbd2
artifact_sha256: 8489f06eda97369486d7fb0eb52ba1fb8113f38db7bbd209428527cf45f34be5
commands: apply-compat.sh；make ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=-csot-sm8250 -j6 qcom/sm8250-xiaomi-umi-csot.dtb Image modules；modules_install；OpenZFS make；check-umi-nas-package.sh
exit: 0
scope: source_sha 是实测未提交源码的 Git tree SHA；同一原生配置及完整暂存源码；增量编译、安装、NAS 模块包和 628 个模块 vermagic 检查
not_covered: 干净全量构建、字节复现、fnOS 新镜像组装与启动、OTA、真机存储及权限恢复、精简候选完整构建和运行时
```
