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
| 真机、刷写 | [验收策略](docs/device-acceptance.md)、[真机验收](docs/flash-acceptance.md) |
| 风险、技术债、计划 | [风险](docs/RISK_REGISTER.md)、[技术债](docs/TECH_DEBT.md)、[计划](docs/implementation-plan.md) |

## 硬边界

- 平台、设备、引导、发行版分层，不引入隐式目标，无证据不声称支持。不单独适配 Debian、Ubuntu（fnOS ARM64 即 Debian 系路径）；U-Boot 保持“已规划”，除非另有实现与验证。
- 在可审查的主题分支工作。任务不隐含同步上游、切换默认分支、改远端或发布。合并 PR 只用 Squash and merge（需明确授权）。保留 Git 历史与实物证据。
- 构建时解析最高正式 Linux Stable 6.18.y，并在同一提交上构建与回归。未知补丁冲突即停止；任何跳过都要有补丁摘要和理由。记录源码 SHA、Linux SHA、profile、包 SHA-256 和日志；CI 另记仓库、运行 ID 与尝试次数。
- 原生 fnOS 只用经核验的官方 ARM64 归档：固定归档字节，只读检查，核对 Btrfs 布局、根 UUID、fstab、模块字节与 vermagic。不提交厂商固件、donor 镜像、签名 URL、凭据或私有设备日志。
- 构建与审计离线。写设备必须有明确授权和匹配的原厂 DTBO 预检。内核、fnOS 用户态与 OTA 结果分开报告。保留既有 UEFI 证据，区分固件诊断与 Linux EFI 交接。仅经受控本地工具发布，且有准确标签、源码与真机证据。
- 保留逐文件 SPDX 与版权，保留导入源码快照与许可，发布二进制前核对源码与分发义务。见 [NOTICE](NOTICE.md)。

状态与证据用语：PASS、FAIL、BLOCKED、NOT RUN、NOT APPLICABLE、UNKNOWN。不得把 QEMU、主机测试或编译当作真机验收。
