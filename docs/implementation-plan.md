# 实施计划

工作包只写依赖与完成条件；当前优先级由 [CONTEXT](CONTEXT.md) 选择。真机授权与操作按[验收策略](device-acceptance.md)和[真机验收](flash-acceptance.md)执行。

| 工作包 | 内容 | 依赖 | 完成条件 |
| --- | --- | --- | --- |
| WP-01 | 6.18.67 `csot-90` 真机内核验收 | 授权；Actions 产物（30 天保留）或同源本地构建 | L3 记录绑定源码 SHA、Linux SHA、包 SHA-256；关闭 R-001 |
| WP-02 | WebDAV/FTP TLS 真机端到端验收 | WP-01 的新镜像 | WebDAV、FTPS 访问记录；关闭 R-002 |
| WP-03 | 从最终 DTB 与镜像核实 GPU OPP、热管理、电量上限默认值 | 无（仅主机） | 结果写入能力表；关闭 R-004、R-005 |
| WP-04 | UEFI 最终内存图与运行时复位 | 真机授权 | [7.3.10 冷重启](xiaomi-umi/evidence/uefi-runtime-reset-20261223/device.md)、[温复位](xiaomi-umi/evidence/uefi-runtime-warm-20261223/reset.md)、[关机与 fnOS RAM 启动](xiaomi-umi/evidence/uefi-power-fnos-20261223.md)通过，R-003 已关闭。[MEMRSV 实机样本](xiaomi-umi/evidence/uefi-memrsv-20261224.md)已通过；持久启动待验 |
| WP-05 | 新镜像的 fnOS 用户态与 OTA 验收 | WP-01 | 分别记录，不互相代替 |
| WP-06 | 首个本仓库 Release | WP-01、WP-05；本地提升工具 | 标签、源码与真机证据齐备；更新 README 事实标记 |
| WP-07 | 修正 `platforms/qualcomm/sm8250/kernel/source.sh` 中补丁清单消息的 `$selected` 未展开 | 无 | 独立 PR，覆盖锁定与 Stable 选源、补丁摘要适配和清单输出 |
| WP-08 | 将稳定的 CSOT 源码改写逐项迁为补丁系列，偿还 TD-006 | 离线固定迁移前后的 Linux SHA、来源快照、配置和工具链 | 各批次提交脚本与补丁的对应关系、来源与验证记录；适合的改动准备上游系列，产品专用差异注明保留下游的原因 |
| WP-09 | 当前项目 `csot` 内核 + fnOS ARM UEFI ISO `trimfs.tgz` 用户态的私有全量镜像刷入验收 | 完整本地镜像、摘要和匹配的原厂 DTBO 预检；设备写入授权已由本次对话给出 | `dtbo → userdata → boot` 全量写入并重启；分别记录内核与用户态的实测范围。RAM 启动不构成此工作包验收，不得在物料未就绪时让用户等待设备操作 |
| WP-10 | 完善 UEFI ISO 用户态首启 SSH/TLS/WebDAV，复建并诊断 Docker | [WP-09 记录](xiaomi-umi/evidence/fnos-uefi-iso-boot-20261209/README.md)；本地锁定的私有 ISO 用户态 | 核对 SSH host keys、首登 home、WebDAV TLS 与 fnOS 管理的开关/认证访问、FTPS；选择存储空间后通过 SSH 核实 Docker unit、daemon 与 API。材料未就绪前不要求用户等待或进入 Fastboot；RAM 启动不算验收 |
| WP-11 | Linux Stable 7.3.y 迁移 | [7.3.10 原生兼容栈](xiaomi-umi/evidence/kernel-7.3-fnos-20261219/README.md) | generic 经 UEFI 到 PID 1，lab 与原生构建、NAS 模块、Recovery 检查，fnOS 存储及 OTA 真机回归；以独立证据决定正式基线 |
| WP-12 | UEFI 只读 UFS 与物理 ESP 实验 | WP-04 的 RAM 启动；[bank 73 独占与交还复核](archive/research/2026-12-24-umi-bank73-handoff.md)仍缺平台独占与交还约定，或可用的 UFS DMA 映射服务 | [bank 73 真机探针](xiaomi-umi/evidence/uefi-ufs-bank73-20261224.md)之后的[主备 GPT 复验](xiaomi-umi/evidence/uefi-gpt-mirror-20261224.md)在同次启动确认双表一致、DMA 停止与 RAM EFI 交接，bank 73 仍为 bypass；[空 RAM 与停机检查](xiaomi-umi/evidence/uefi-esp-handoff-20261224.md)、[4 KiB GPT/ESP 回读](xiaomi-umi/evidence/uefi-esp-4kn-20261224.md)覆盖主机。等待唯一匹配的物理 ESP 和 DMA 条件后再验证真机交接及排除 ABL 回退；持久安装与 GRUB 另验 |
| WP-13 | U-Boot EFI 与 fnOS OTA | [历史 OTA](xiaomi-umi/evidence/fnos-ota-c1193-c1275-20261226.md)、[全清重刷](xiaomi-umi/evidence/uboot-clean-c1193-reflash-20261227.md) | c1193→c1275 OTA 启动确认通过。本轮清除 userdata 和 sda35，重刷 c1193 并启动，首启存储计数为 0。账号、journal、建卷和真实 OTA 待验；冷启动、断电恢复和回滚复验是完成条件；安装器另验 |

## WP-09/WP-10 当前进度（2026-12-10）

私有候选包 `umi-flash-d64d05689e4de60531f83da0e9b24cd7cc2674e8` 已完成 `dtbo → userdata → boot → reboot` 全量刷写，项目内核 `6.18.67-csot90-sm8250` 启动并挂载 Btrfs；NCM/ACM、WebUI 与 SSH 可用，首次 SSH 登录创建 `/home/xiaoluo`（0700）。WebDAV 手动运行稳定超过 4 分钟；用户从 WebUI 开启时报告错误，重载后开关为开、服务为 enabled/active，端口可访问。`share_service` 在启动前记录 `Not found service`，弹窗具体原因仍待查；认证文件访问、FTPS 及配置存储后的 Docker 尚未验收，WP-10 继续开放。源码 `d64d056` 已推送 PR #18；当前 head 的 6 项 CI 全绿。完整记录与范围见[刷写证据](xiaomi-umi/evidence/fnos-uefi-iso-boot-20261209/README.md)。

## WP-08 迁移边界

- 先试迁稳定且范围小的变更，例如触摸配置用的 GPI DMA 匹配项；按子系统拆分功能补丁与 DTS、绑定和构建接线。板级差异归设备层，可复用 SoC 修复归平台层。Python 继续负责按 profile 选择补丁、检查和输入相关的生成，不把 donor 内容固化进补丁。
- 补丁明确应用顺序、来源和许可，按 [PROVENANCE](PROVENANCE.md) 处理冲突。替换每段脚本前，同一 Linux SHA 上比较改动后的源码、有效配置、相关 DTB 与模块清单；回归默认 profile 及受影响功能的启用/禁用组合。
- 可独立上游化的改动先对目标子系统树复核，按维护者要求准备测试与补丁；经授权后提交。上游尚未接受或验证的改动不声称已合入。
