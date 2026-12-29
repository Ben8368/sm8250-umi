# 实施计划

## 固件迁移

| 阶段 | 交付判据 |
| --- | --- |
| M1 固件独立 | U-Boot 独立构建，EDK2 退役并保留[原证据](archive/README.md#已退役固件)，自建内核冻结。 |
| M2 内核收敛 | 原构建可从归档复现，官方内核过渡路径可启动后移除自建内核入口。 |
| M3 标准 UEFI | 保留标准 EFI 入口，验证 USB Host、EFI Block I/O、GOP、FAT/ESP、ARM64 GRUB 与 Umi 工作 DTB。 |
| M4 Recovery 基础 | 定义[独立恢复环境](architecture/umi-recovery.md)，实现官方 ISO 校验、只读提取与系统分区计划；以合成夹具测试。 |
| M5 内置安装 | 构建独立 RAM Recovery 和 U-Boot 入口，部署系统归档及 Umi 启动适配。验证 GPT、其他 LUN 和数据卷不变，完成重启与保留数据重装。 |
| M6 官方更新 | 已安装系统走原生 OTA，验证冷启动与异常恢复。 |
| M7 通用性 | 在外置独立磁盘验证原版 fnOS 安装器与 ESP 重启，并用另一套标准 ARM64 Linux 介质验证 UEFI。 |
| M8 移除过渡层 | 原生启动和更新通过后移除剩余 BSP、镜像和 OTA 适配。 |

M4–M5 的实现顺序为离线输入与布局检查、内存 Recovery 启动、受限写入与读回、掉电恢复、真机安装和重装。首次分区初始化单独设计与验收。外置官方安装器的验证独立进行。

M4–M5 进展见[能力表](xiaomi-umi/capabilities.md)。EFI 交接已实测，受限写入和读回已实现，真机重装与掉电恢复待验。

## 过渡路径与历史工作包

WP-01、WP-06 至 WP-08 及 WP-11 随自建内核冻结。下表保留原验收入口和范围。

工作包只写依赖与完成条件；当前优先级由 [CONTEXT](CONTEXT.md) 选择。真机授权与操作按[验收策略](xiaomi-umi/device-acceptance.md)和[真机验收](xiaomi-umi/flash-acceptance.md)执行。

| 工作包 | 内容 | 依赖 | 完成条件 |
| --- | --- | --- | --- |
| WP-01 | 6.18.67 `csot-90` 真机内核验收 | 授权；Actions 产物（30 天保留）或同源本地构建 | L3 记录绑定源码 SHA、Linux SHA、包 SHA-256；关闭 R-001 |
| WP-02 | WebDAV/FTP TLS 真机端到端验收 | WP-01 的新镜像 | WebDAV、FTPS 访问记录；关闭 R-002 |
| WP-03 | 从最终 DTB 与镜像核实 GPU OPP、热管理、电量上限默认值 | 无（仅主机） | 结果写入能力表；关闭 R-004、R-005 |
| WP-05 | 新镜像的 fnOS 用户态与 OTA 验收 | WP-01 | 分别记录，不互相代替 |
| WP-06 | 首个本仓库 Release | WP-01、WP-05；本地提升工具 | 标签、源码与真机证据齐备；更新 README 事实标记 |
| WP-07 | 修正 `platforms/qualcomm/sm8250/kernel/source.sh` 中补丁清单消息的 `$selected` 未展开 | 无 | 独立 PR，覆盖锁定与 Stable 选源、补丁摘要适配和清单输出 |
| WP-08 | 将稳定的 CSOT 源码改写逐项迁为补丁系列，偿还 TD-006 | 离线固定迁移前后的 Linux SHA、来源快照、配置和工具链 | 各批次提交脚本与补丁的对应关系、来源与验证记录；适合的改动准备上游系列，产品专用差异注明保留下游的原因 |
| WP-09 | 当前项目 `csot` 内核 + fnOS ARM UEFI ISO `trimfs.tgz` 用户态的私有全量镜像刷入验收 | 完整本地镜像、摘要和匹配的原厂 DTBO 预检；设备写入授权已由本次对话给出 | `dtbo → userdata → boot` 全量写入并重启；分别记录内核与用户态的实测范围。RAM 启动不构成此工作包验收，不得在物料未就绪时让用户等待设备操作 |
| WP-10 | 完善 UEFI ISO 用户态首启 SSH/TLS/WebDAV，复建并诊断 Docker | [WP-09 记录](xiaomi-umi/evidence/fnos-uefi-iso-boot-20261209/README.md)；本地锁定的私有 ISO 用户态 | 核对 SSH host keys、首登 home、WebDAV TLS 与 fnOS 管理的开关/认证访问、FTPS；选择存储空间后通过 SSH 核实 Docker unit、daemon 与 API。材料未就绪前不要求用户等待或进入 Fastboot；RAM 启动不算验收 |
| WP-11 | Linux Stable 7.3.y 迁移 | [7.3.10 原生兼容栈](xiaomi-umi/evidence/kernel-7.3-fnos-20261219/README.md) | generic 经 UEFI 到 PID 1，lab 与原生构建、NAS 模块、Recovery 检查，fnOS 存储及 OTA 真机回归；以独立证据决定正式基线 |
| WP-13 | U-Boot EFI 与 fnOS OTA | [新装 OTA](xiaomi-umi/evidence/uboot-webui-ota-autonomous-20261228.md)、[回退诊断](xiaomi-umi/evidence/uboot-trial-diagnostics-20261228.md) | 无卷首轮通过。带卷保留测试文件，人工重试后确认 c1275。补带卷首轮自动切换、第二组官方内核、冷启动与断电恢复。候选挂起失联后须自动回到稳定槽、恢复管理连接，全程不按电源键。安装器另验 |

## WP-09/WP-10 当前进度（2026-12-10）

私有候选包 `umi-flash-d64d05689e4de60531f83da0e9b24cd7cc2674e8` 已完成 `dtbo → userdata → boot → reboot` 全量刷写，项目内核 `6.18.67-csot90-sm8250` 启动并挂载 Btrfs；NCM/ACM、WebUI 与 SSH 可用，首次 SSH 登录创建 `/home/xiaoluo`（0700）。WebDAV 手动运行稳定超过 4 分钟；用户从 WebUI 开启时报告错误，重载后开关为开、服务为 enabled/active，端口可访问。`share_service` 在启动前记录 `Not found service`，弹窗具体原因仍待查；认证文件访问、FTPS 及配置存储后的 Docker 尚未验收，WP-10 继续开放。源码 `d64d056` 已推送 PR #18；当前 head 的 6 项 CI 全绿。完整记录与范围见[刷写证据](xiaomi-umi/evidence/fnos-uefi-iso-boot-20261209/README.md)。

## WP-08 迁移边界

- 先试迁稳定且范围小的变更，例如触摸配置用的 GPI DMA 匹配项；按子系统拆分功能补丁与 DTS、绑定和构建接线。板级差异归设备层，可复用 SoC 修复归平台层。Python 继续负责按 profile 选择补丁、检查和输入相关的生成，不把 donor 内容固化进补丁。
- 补丁明确应用顺序、来源和许可，按 [PROVENANCE](PROVENANCE.md) 处理冲突。替换每段脚本前，同一 Linux SHA 上比较改动后的源码、有效配置、相关 DTB 与模块清单；回归默认 profile 及受影响功能的启用/禁用组合。
- 可独立上游化的改动先对目标子系统树复核，按维护者要求准备测试与补丁；经授权后提交。上游尚未接受或验证的改动不声称已合入。
