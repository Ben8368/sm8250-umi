# SM8250-UMI Agent 入口

每轮先读 [CONTEXT](docs/CONTEXT.md) 和 [LESSONS](docs/LESSONS.md)，再按任务只读下表的权威文档。事实以权威位置为准，不从旧文档、聊天或记忆推断。

| 任务 | 先读 |
| --- | --- |
| 文档、状态、证据措辞 | [GOVERNANCE](docs/GOVERNANCE.md)、[QUALITY](docs/QUALITY.md) |
| 设备能力与验证状态 | [能力表](docs/xiaomi-umi/capabilities.md) |
| 源码、开发语言 | [ARCHITECTURE](docs/ARCHITECTURE.md)、[QUALITY](docs/QUALITY.md) |
| 跨层改动、新目标 | [ARCHITECTURE](docs/ARCHITECTURE.md)、[PRODUCT](docs/PRODUCT.md) |
| 构建、内核选版、发布 | [构建](docs/xiaomi-umi/build.md)、[发布](docs/xiaomi-umi/release.md) |
| 检查工具与 CI | [CI](docs/CI.md) |
| 来源、许可、第三方 | [PROVENANCE](docs/PROVENANCE.md)、[NOTICE](NOTICE.md) |
| 流程、授权、Git | [AI_RULES](docs/AI_RULES.md) |
| 真机、刷写 | [验收策略](docs/xiaomi-umi/device-acceptance.md)、[真机验收](docs/xiaomi-umi/flash-acceptance.md) |
| 风险、技术债、计划 | [风险](docs/RISK_REGISTER.md)、[技术债](docs/TECH_DEBT.md)、[计划](docs/implementation-plan.md) |

## 硬边界

- 在主题分支工作并保留历史与实物证据。Git、授权和 Squash 合并见 [AI_RULES](docs/AI_RULES.md)。
- 保持平台、设备、引导、发行版分层及 [PRODUCT](docs/PRODUCT.md) 的支持范围。
- 构建和审计可联网或离线执行。联网获取的源码与物料按 [PROVENANCE](docs/PROVENANCE.md) 核对来源、版本和锁定摘要，并记录实际依赖版本。
- 用户要求刷写时，直接用本项目镜像写入指定分区，成功后重启。所有刷写均无需额外的设备查询、DTBO 读回、历史身份比对或刷前核验。刷写顺序见 [真机验收](docs/xiaomi-umi/flash-acceptance.md)。内核、fnOS 用户态、OTA 与 UEFI 各自按实测范围记录，证据口径见 [QUALITY](docs/QUALITY.md)。
