# 文档治理审计（2026-12-07）

日期：2026-12-07
范围：仓库所有受 Git 跟踪的文档，对照 `main` 的代码、工作流、GitHub 状态与既有证据。只做静态与只读核对，不含真机、刷写或构建。本记录是时点结论，不随后续状态更新；现行状态见[上下文](../../CONTEXT.md)与[能力表](../../xiaomi-umi/capabilities.md)。

## 基线

| 项目 | 值 |
| --- | --- |
| 仓库与分支 | `Ben8368/sm8250-umi`，工作分支 `codex/docs-governance`，默认分支 `main` |
| 起点提交 | `8184eee5b47c11d6d013757b60c25cc9dd42daa9`（PR #2 合并） |
| 已合并 PR | #1 恢复 Linux Stable 6.18.67 构建；#2 在 QEMU 运行 EDK2 诊断回归 |
| 标签与 Release | 0 个标签、0 个 Release（`gh api` 查询） |
| 历史 Release 所在 | `Ben8368/fnnas`、`misaka-link/umi-linux`（见[来源](../../PROVENANCE.md)） |
| 已知最新构建 | Actions 运行 47749536037，Linux v6.18.67，见下方证据记录 |

## 发现

类型：S 状态过期，I 身份，R 发布，P 路径，L 许可，U 未知，B 缺陷（范围外）。

| ID | 类型 | 位置 | 原文与可核实事实 | 影响与权威来源 | 处理 |
| --- | --- | --- | --- | --- | --- |
| D-01 | I | `docs/xiaomi-umi/README.md` 标题与来源段 | 标题称 FnNAS Qualcomm，来源段称“直接对齐 FnNAS 上游”；`Ben8368/fnos-xiaomi-umi` 无法解析 | 误示仓库身份；权威为[架构](../../ARCHITECTURE.md)与[出处](../../PROVENANCE.md) | 改写标题与来源，标注该仓库为 UNKNOWN |
| D-02 | S | `README.md`、`README.zh-CN.md` | 两份 README 仍写 6.18.67 在 TDM 冲突处停止；PR #1 已合并，Actions 构建成功 | 误报阻塞；权威为[上下文](../../CONTEXT.md) | README 去掉动态状态，改指向上下文 |
| D-03 | S | `docs/known-issues.md` | WebDAV/FTP 的 TLS 问题仍写作未解决；`native-rootfs.py` 已接入 `umi-share-tls.service`，但无真机结果 | 状态应为“已实现待验证”；权威为能力表与 R-002 | 顶部加现状节，原记录不改 |
| D-04 | P | `docs/xiaomi-umi/build.md` | 引用 `.\scripts\open-usb-console.ps1`，实际在 `tools/device/`；“迁移期间”一句已过期 | 命令不可运行 | 改路径并删过期句 |
| D-05 | R | `docs/xiaomi-umi/release.md`、README 下载说明 | 把迁移前历史 Release 与本仓库 Release 混写；本仓库 0 个 Release | 可能被当作本仓库发布；权威为 `release.md` | 拆分三类来源 |
| D-06 | R | `docs/xiaomi-umi/RELEASE-NOTES.md` | 模板写“FnNAS 提交” | 与来源口径不一致 | 改为本仓库源码提交 |
| D-07 | P | `docs/architecture/qualcomm-port-history.md` | 引用的旧提交不在本仓库历史中，实际在 `Ben8368/fnnas` | 追溯失败；见 R-006 | 注明所在仓库 |
| D-08 | S | 原“基线能力矩阵”电量上限 | 写“默认 70% 停、65% 复充”；`battery-charge-limit` 默认 75/70，且原生镜像是否安装该服务未知 | 参数与安装状态均不实；见 R-005 | 矩阵归档，能力表给出 75/70 与未知项 |
| D-09 | U | 原矩阵 GPU 超频 | 写基线超频 800/900 MHz；仓库基线 DTS 的 GPU OPP 为 305–670 MHz，未从最终 DTB 核实 | 热风险未知；见 R-004 | 能力表标注边界 |
| D-10 | S | 原矩阵 Docker、Venus | 原文“内核选项完备”“H.264/HEVC 硬解”来自外部 Debian 基线，不是本项目验证 | 外部结果被读作本项目能力 | 能力表标 `已实现待验证` 或 `未验证` |
| D-11 | S | 原矩阵显示 60/90 Hz | 原文把 60 与 90 Hz 的 RAM 探针、原生安装、实验内核混在一张表 | 无法分辨证据级别 | 能力表分 `display-csot-60/90` |
| D-12 | I | 原矩阵“已验证可用” | 目标系统为 Debian 13，标题却写“现有硬件支持情况” | 与原生 fnOS 结论混淆 | 原文归档并加范围头 |
| D-13 | L | `NOTICE.md` 第 101 行 | “参考 0013 调试参数”摘要有 63 个十六进制字符，不是合法 SHA-256；仓库中无匹配文件 | 无法核对该参考补丁；见 R-010 | 不改写，登记风险 |
| D-14 | P | `NOTICE.md` 标题与路径 | 标题为“FnNAS 许可与出处声明”；`renas`、`rekernel`、`make-fnnas/` 等旧路径已不存在 | 读者找不到被引用路径 | 改标题，加迁移路径表，保留全部署名 |
| D-15 | P | `docs/architecture/boot-architecture.md` | 把计划中的 U-Boot 路径写成反引号路径，路径不存在 | 暗示 U-Boot 已落地 | 去掉反引号，标注计划 |
| D-16 | P | `edk2/README.md`、`usb-replay.md`、`native-ota.md` | 含本机盘符归档路径；历史审计含本机用户目录路径 | 泄露本机信息；见 R-009、TD-001 | 不改历史，登记并由检查器限定范围 |
| D-17 | S | 迁移报告与迁移审计 | 记录的是迁移时点结果，无时点说明，读起来像现状 | 时点结果被当作现状 | 顶部加范围说明，结果不改 |
| D-18 | B | `platforms/qualcomm/sm8250/kernel/source.sh` | 补丁清单消息中的 `$selected` 未在 printf 中展开 | 仅影响消息，非本任务；见 WP-07 | 不改产品代码，另开 PR |

## UEFI 阶段记录

| 阶段 | 证据 | 状态 |
| --- | --- | --- |
| 固件构建 | Actions 运行 47749569294 成功（`codex/uefi-qemu-ci` 手动触发）；本次未取得完整 L2 字段 | 实验性 |
| QEMU 诊断回归 | PR #2 与运行 47750137878 成功 | 仅模拟器，不是 L3 |
| 真机 UEFI 入口与诊断 | 2026-12-04 记录见[归档索引](../README.md) | 实验性 |
| 保留区核对 | FDT 审计仅覆盖 IPC SHM 与 BOOT INFO | 未完成，R-003 |
| Linux EFI Stub 与 `ExitBootServices()` | 无记录 | 已规划，未测 |

## 证据记录

构建结果只证明 CI 产物，不是真机验收。`artifact_sha256` 是 Actions artifact zip 的 digest，不是包内文件的摘要。

```umi-evidence
level: L2
claim: Build Umi kernel 在 csot-90 profile 下以 Linux v6.18.67 构建并通过工作流内的校验步骤
result: PASS
date: 2026-12-07
environment: GitHub Actions ubuntu-24.04 镜像 20261129.29.1，runner 2.338.2
origin: ci
repository: Ben8368/sm8250-umi
branch: main
source_sha: 790aa9d0bc737ebe97d484882fc1ffcc5a52e80b
linux_sha: 18432203ad73e7a43af5a25973d8c8f0746a8121
profile: csot-90
toolchain: apt 的 gcc-aarch64-linux-gnu，版本见运行日志
config: UMI_KERNEL_VERSION=auto，UMI_LINUX_SOURCE=stable-mirror，PACKAGE_UMI_KERNEL=true
artifact_sha256: a4959754ba99aa3d1aebc3fceab9328874104d7de8da625929acdc85f5ea006b
commands: 工作流 Build Umi kernel 的构建、RAM Recovery 协议测试与 NAS 模块检查步骤
exit: NOT APPLICABLE: 各步骤结论为 success，未取得单独退出码
scope: x86-64 主机上的交叉构建与包内静态检查
not_covered: 真机启动、显示、USB、WebUI、共享服务、OTA；产物保留 30 天
ci_run_id: 47749536037
ci_attempt: 1
```

本次文档治理改动的本地检查，工作区尚未提交：

```umi-evidence
level: L1
claim: 文档治理检查器、仓库检查与 51 项检查器测试通过，tools/verify/ci-check.sh 完整通过
result: PASS
date: 2026-12-07
environment: Windows 11 与 Python 3.14.2；WSL Ubuntu-24.04 与 Python 3.12.3
origin: local
source_sha: 8184eee5b47c11d6d013757b60c25cc9dd42daa9
commands: python -B tools/verify/docs_governance.py；python -B tools/verify/check-repository.py；python -B -m unittest discover -v -s tools/verify/tests；bash tools/verify/ci-check.sh（WSL）；actionlint 1.7.12 检查 ci.yml 与 build-kernel.yml；git diff --check
exit: 0
scope: 起点提交加未提交的文档与检查器改动；检查器只验证结构、格式和已登记的事实标记
not_covered: 内容真实性；GitHub Actions 上的运行（NOT RUN）；构建、真机与发布；shellcheck 未安装
```

## 审计报告

| 维度 | 灯 | 依据 |
| --- | --- | --- |
| 事实一致 | 黄 | 18 项发现均已修正或登记；D-13 保持 UNKNOWN，D-18 留给 WP-07 |
| 防漂移机制 | 绿 | 检查器与测试已接入 CI |
| 真机证据 | 红 | 6.18.67 包无 L3 记录 |
| 发布 | 红 | 本仓库无标签与 Release |

本次修正前这些差异没有任何自动检查能发现。后续本地检查的结果单独记为 L1 证据，不并入本记录。
