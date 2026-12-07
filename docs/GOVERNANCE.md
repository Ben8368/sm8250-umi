# 文档治理

文档职责互斥，每类事实只有一个权威位置（SSOT）；其他文档最多保留一句摘要和链接。状态、证据与历史分开存放。

人类入口：[README](../README.md) → [文档索引](README.md)。Agent 入口：[AGENTS](../AGENTS.md) → [CONTEXT](CONTEXT.md) → [LESSONS](LESSONS.md)，再按任务路由读取必要章节。

## 职责矩阵

| 事实类别 | 唯一权威位置 |
| --- | --- |
| 当前阶段、全局状态摘要、最多三项近期优先级 | [CONTEXT](CONTEXT.md) |
| 目标、非目标、MVP、支持范围 | [PRODUCT](PRODUCT.md) |
| 平台、设备、引导、发行版、工具的跨层契约及开发语言 | [ARCHITECTURE](ARCHITECTURE.md) |
| Agent 工作流程、审查、Git、授权 | [AI_RULES](AI_RULES.md) |
| 证据等级、状态维度、质量门禁（含源码行数） | [QUALITY](QUALITY.md) |
| 自动检查、工具用法与 CI 接线 | [CI](CI.md) |
| 文档职责、预算与范围例外 | 本文 |
| 来源与供应链规则 | [PROVENANCE](PROVENANCE.md)；来源清单见[来源锁](architecture/source-locks.md) |
| 来源版本与哈希 | 机器可读锁文件（`*.lock`、`source-lock.json`、`source.sh`） |
| 许可与版权 | [LICENSE](../LICENSE)、[NOTICE](../NOTICE.md)、逐文件声明 |
| 设备能力与状态 | [能力表](xiaomi-umi/capabilities.md) |
| 构建命令 | [构建指南](xiaomi-umi/build.md)与脚本 `--help` |
| 发布与验收要求 | [发布](xiaomi-umi/release.md)、[真机验收](flash-acceptance.md)、[验收策略](device-acceptance.md) |
| UEFI 阶段状态 | [EDK2 验收门](../boot/loaders/edk2/README.md#acceptance-gates) |
| 实际 Release、PR、CI | 托管平台页面与准确运行记录 |
| 风险与未证实假设 | [RISK_REGISTER](RISK_REGISTER.md) |
| 有意的工程妥协 | [TECH_DEBT](TECH_DEBT.md) |
| 工作包与依赖 | [implementation-plan](implementation-plan.md) |
| 长期决策 | [ADR](ADR/README.md) |
| 历史测试、审计、研究 | [archive](archive/README.md)及既有证据路径 |

## 维护规则

- 任务完成后只更新确实变化的权威位置。重复正文改为链接。
- 反引号包裹的仓库路径必须存在；规划中的路径用普通文字。
- 超限先去重、调整职责、归档；不得压缩文字、编号拆分或扩大豁免绕过预算。
- 历史记录不改写，不因历史传出链接失效而阻断检查。活动索引仍须指向有效位置；更正写入新记录并指向旧记录，归档文件需要日期和范围。
- 入口预算受工具常量上限约束，本表只能调低；治理文档不得进入例外范围。

## 预算

适用于活动治理文档。构建指南、设备手册、硬件专题、源码旁说明、许可证、第三方文档和历史证据按职责豁免：删除步骤、失败条件或安全信息比超限更糟。

| 路径 | 行 | 字符 | 依据 |
| --- | --- | --- | --- |
| `AGENTS.md` | 30 | 1500 | Agent 每轮默认读取 |
| `README.md`, `README.zh-CN.md` | 45 | 2200 | 人类入口，中英文同等 |
| `docs/CONTEXT.md` | 22 | 750 | 每轮默认读取 |
| `docs/LESSONS.md` | 10 | 400 | 每轮默认读取，仅索引 |
| `docs/ADR/[0-9]*.md` | 30 | 1800 | 单篇决策 |
| `docs/GOVERNANCE.md` | 90 | 5500 | 含机器读取的预算、范围和退役路径表 |
| `CONTRIBUTING.md`, `docs/PRODUCT.md`, `docs/ARCHITECTURE.md`, `docs/AI_RULES.md`, `docs/QUALITY.md`, `docs/CI.md`, `docs/PROVENANCE.md`, `docs/RISK_REGISTER.md`, `docs/TECH_DEBT.md`, `docs/implementation-plan.md`, `docs/lessons/*.md` | 60 | 3500 | 其他治理活动文档 |

## 范围

检查器按下表豁免部分检查；类别含义见 [CI](CI.md)。

| 类别 | 路径 | 依据 |
| --- | --- | --- |
| history | `docs/archive/reviews/*`, `docs/archive/research/*` | 带日期的审计与研究；索引本身仍受检查 |
| history | `docs/xiaomi-umi/evidence/*` | 真机与构建证据，保留原路径避免断链 |
| history | `docs/architecture/migration-report.md`, `docs/architecture/migration-audit.md` | 迁移时点记录 |
| history | `docs/xiaomi-umi/uefi/official-arm-iso-audit.md` | 带日期的静态审计 |
| local-path | `boot/loaders/edk2/README.md`, `boot/loaders/edk2/usb-replay.md`, `docs/xiaomi-umi/native-ota.md` | 混合文档，引用外部证据归档位置，见 TD-001 |
| legacy-ok | `NOTICE.md`, `docs/architecture/qualcomm-port-history.md`, `docs/umi-trimafs-vm.md` | 来源与历史说明，可写旧名称与外部路径 |
| third-party | `platforms/qualcomm/sm8250/sources/*` | 导入的第三方快照，原文不改 |

## 退役路径

下列名称不得在活动文档中作为现行入口出现（`legacy-ok` 与 `history` 除外）。

| 模式 | 现行入口 |
| --- | --- |
| `make-fnnas/`, `renas`, `rekernel` | `tools/build/`、`tools/verify/`、`platforms/`、`devices/`、`distributions/` |
