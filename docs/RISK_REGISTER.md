# 风险台账

只记录未证实的假设、未知能力与安全风险及其关闭条件。关闭后移入带日期的[归档](archive/README.md)并保留 ID。有意的工程妥协见 [TECH_DEBT](TECH_DEBT.md)。

| ID | 风险 | 影响 | 关闭条件 |
| --- | --- | --- | --- |
| R-001 | 6.18.67 `csot-90` 包没有真机验收 | 无法声称新内核可用 | 授权后有绑定该包摘要的 L3 记录（[WP-01](implementation-plan.md)） |
| R-002 | WebDAV UI 开启动作曾报错但刷新后状态为开；报错原因、认证文件访问及 FTPS 尚无真机端到端结果；客户端可能经 HTTP 5005 发送缓存的 Basic 凭据 | 共享服务可用性和凭据传输保护未知 | WebDAV 开关操作无误且状态一致、TLS 认证文件访问、WebDAV 启用时 HTTP 5005 禁用、FTPS TLS/访问记录（WP-02/WP-10） |
| R-004 | GPU 默认 OPP 上限与热管理未从最终 DTB 核实 | 长时间运行的功耗与温度风险未知 | 最终 DTB 解析结果写入能力表（WP-03） |
| R-005 | 原生镜像是否安装并启用电量上限服务未知 | 长期插电的电池保护未知 | 镜像审计或真机记录确认（WP-03） |
| R-006 | 旧提交只存在于 Ben8368/fnnas，本仓库历史已重建 | 来源追溯依赖外部仓库保持可用 | 保存可校验的历史包或维护者确认长期保留 |
| R-007 | Actions 产物保留 30 天 | 包摘要与日志过期 | 晋升或验收前取走产物并记录摘要 |
| R-008 | 官方 fnOS 归档的下载 URL 仍在外部镜像仓库 | 获取失败或字节变化 | 取得已核验的等价端点，或确认仅用本地归档字节 |
| R-009 | 历史审计文档含本机用户目录路径 | 泄露本机用户名 | 活动文档已使用[脱敏索引](xiaomi-umi/evidence-index.md)，历史原件的路径可见性待维护者决定 |
| R-010 | NOTICE 中参考补丁 0013 的摘要只有 63 个十六进制字符，仓库内无匹配文件 | 无法核对该参考补丁的来源 | 维护者提供完整摘要与来源，或确认删除该句 |
| R-011 | 手机作为 NAS 的长期可靠性未经系统验收：电池长期插电与温控、UFS 写入寿命、USB 硬盘、异常断电恢复、Btrfs 完整性及非空卷 OTA 均有缺口 | 可能造成电池老化、数据损坏或恢复失败；短时启动/空卷测试不能覆盖 | 按验收策略制定非破坏性、可复现的长期与故障恢复方案；绑定镜像/卷身份和日志逐项记录，禁止把未经授权的断电或破坏性测试当默认步骤 |
| R-012 | 部分历史证据依赖维护者本地归档、短期 CI 产物或外部仓库/镜像，第三方无法独立复核全部记录 | 来源、许可和结论可能随外部资源失效而不可复现 | 建立可公开分发的证据索引；按来源/许可归档可分享的日志与产物并校验摘要，对不可归档项明确标记范围与 UNKNOWN（关联 R-006–R-009） |
| R-013 | RX1619 的 power-good epoch 依赖 GPIO IRQ 已锁存的边沿；同步待处理线程中断仍无法证明硬件未锁存的快速断开重连 | 主机回归不能证明实际会话身份、充电退出或隔离 | 授权后在目标机上核对 PG 边沿、遥测采样与 SMB5 退出日志，并测量路径隔离；范围见[无线 RX](../devices/xiaomi/umi/kernel/drivers/power/wireless/WIRELESS-RX.md) |
| R-014 | 7.3.y 上 TRIM 的 VFS/ACL、Btrfs、TRIMAFS 与 MD 接口变化，特别是 DFR、位图和 reshape | 原生 fnOS 权限、数据一致性与存储运行时待验收 | WP-11 的拆分兼容栈已通过主机增量编译与 NAS 模块包检查，仍需 fnOS 镜像及真机存储、恢复运行时回归；6.18.y 可显式选源 |
| R-015 | [无卷新装 OTA](xiaomi-umi/evidence/uboot-webui-ota-autonomous-20261228.md)自动切换通过。[此前带卷 OTA](xiaomi-umi/evidence/uboot-ota-reliability-20261228.md)首次回退。[原挂起试验](xiaomi-umi/evidence/uboot-trial-diagnostics-20261228.md)需人工重启，[守护与带卷复测](xiaomi-umi/evidence/umi-reliability-20261229.md)中 c1193 挂起自动恢复，临时挂载的 ZFS 卷随官方更新首轮确认 c1275。[旧日志](xiaomi-umi/evidence/c1275-full-log-triage-20261227.md)记录登记时读取 current 槽返回 `EIO` | 内核回退时用户态仍是新版。历史回退、复位和槽位读错的原因未知 | 真机复核登记读槽、槽位摘要、存储错误计数和完整内核 I/O 日志。复测原生登记卷、其他版本、冷启动、断电和看门狗接管后挂起，见 [WP-13](implementation-plan.md) |
| R-016 | [全清重刷](xiaomi-umi/evidence/uboot-clean-c1193-reflash-20261227.md)前曾出现 mdadm 扫描阻塞和 udev-settle 超时。[12 月 28 日另一轮全清试验](xiaomi-umi/evidence/uboot-ota-reliability-20261228.md)已在 WebUI 建立 Basic Btrfs 卷，测试文件跨升级、回退及重试保持一致 | 首启阵列扫描与超时原因仍未核清 | 复核相应首启完整 journal、分区状态、mdadm 与 udev-settle 结果，保留自动组装功能 |
| R-017 | 官方安装器接管后可能枚举全部 UFS LUN，分区保留行为待验证 | 内部目标选错或整盘重建可能覆盖厂商分区 | 按[官方介质验收策略](xiaomi-umi/device-acceptance.md#official-arm64-media)先用独立外盘；内部安装验证既有分区选择、主备 GPT 和其他 LUN 保全 |
| R-018 | [M5 首装与重装](xiaomi-umi/evidence/umi-recovery-m5-hardware-20261229.md)的离线写入保护通过。[跨启动对照](xiaomi-umi/evidence/umi-recovery-m5-lun-diff-20261229.md)复现主 LUN 摘要变化，实测仅 `logfs` 更新 | [非空卷重装](xiaomi-umi/evidence/umi-reliability-20261229.md)后手动导入并在 WebUI 挂载，再启动自动挂载。物理掉电未验 | 保留分段摘要，验证授权掉电、跨重装发现与多账号权限 |
