# 归档索引

归档只保存带日期的历史记录，不代表当前状态。现状见[上下文](../CONTEXT.md)与[能力表](../xiaomi-umi/capabilities.md)。

既有证据保留在原路径以免外部链接失效，由本索引登记。记录不改写，更正另写新记录。新归档文件顶部写 `日期：YYYY-MM-DD` 与 `范围：`，并在此登记。

## 审计与研究

| 日期 | 记录 | 范围 |
| --- | --- | --- |
| 2026-12-29 | [Umi 重装与异常恢复](../xiaomi-umi/evidence/umi-reliability-20261229.md) | 非空卷、停传后自动进入 Recovery 和试启动恢复 |
| 2026-12-29 | [Umi Recovery 7.3.11](../xiaomi-umi/evidence/umi-recovery-7311-20261229.md) | 稳定内核、独立载荷与真机串口验收 |
| 2026-12-29 | [Umi Recovery M5 真机安装](../xiaomi-umi/evidence/umi-recovery-m5-hardware-20261229.md) | USB 停传、真机首装与重装、受保护区域比较 |
| 2026-12-29 | [Umi M5 跨启动差异定位](../xiaomi-umi/evidence/umi-recovery-m5-lun-diff-20261229.md) | 主 UFS LUN 分段摘要与 logfs 对照 |
| 2026-12-29 | [Umi Recovery M5](../xiaomi-umi/evidence/umi-recovery-m5-20261229.md) | 安装器构建、写入保护夹具和真机目标检查 |
| 2026-12-29 | [Umi 技术债回归与 Recovery 验收](../xiaomi-umi/evidence/umi-debt-20261229.md) | U-Boot、ABL 诊断构建和 HASH 真机对照 |
| 2026-12-29 | [技术债偿还记录](reviews/2026-12-29-debt.md) | Modem 与工程维护 |
| 2026-12-28 | [Umi Recovery 7.3 构建试验](../xiaomi-umi/evidence/umi-recovery-73-build-20261228.md) | 7.3.10 固件编译与 7.3.11 选源、暂存和对象编译 |
| 2026-12-28 | [Umi Recovery 7.3.10 RAM 启动](../xiaomi-umi/evidence/umi-recovery-73-ram-20261228.md) | ABL 直启、串口与块设备列表 |
| 2026-12-28 | [Umi Recovery 临时启动试验](../xiaomi-umi/evidence/umi-recovery-ram-20261228.md) | 菜单显示、Recovery 选择返回与 Linux 探针黑屏 |
| 2026-12-28 | [Umi Recovery 只读原型构建](../xiaomi-umi/evidence/umi-recovery-build-20261228.md) | 本地工作树交叉编译、封装与 DTBO 预检，真机未验 |
| 2026-12-24 | [Umi U-Boot 串口与 UFS 探测](../xiaomi-umi/evidence/uboot-serial-ufs-20261224.md) | ABL 临时启动和 USB ACM 交互，UFS 链路失败及复位脚对照 |
| 2026-12-25 | [Umi U-Boot V6 Btrfs 只读验收](../xiaomi-umi/evidence/uboot-btrfs-v6-20261225.md) | 真机目录与文件读取、离线 CRC32 对照 |
| 2026-12-25 | [Umi U-Boot EFI 与持久启动](../xiaomi-umi/evidence/uboot-efi-persistent-20261225.md) | Zstd 读取、EFI 应用、Linux 交接与固定配置重启 |
| 2026-12-25 | [Umi U-Boot 动态槽 RAM 验收](../xiaomi-umi/evidence/uboot-efi-slots-20261225.md) | 7.3.10 与官方 c1193 交接、早期驱动、fnOS 多用户模式和 USB 网络 |
| 2026-12-25 | [Umi U-Boot 交接前回退](../xiaomi-umi/evidence/uboot-efi-fallback-20261225.md) | 官方 c1193 外置驱动重建、双槽校验与 sandbox 故障测试 |
| 2026-12-25 | [Umi 官方内核与回退真机复验](../xiaomi-umi/evidence/uboot-efi-fallback-ram-20261225.md) | 无计时器 c1193、缺失 current 时自动进入 previous、充电节点缺失和原生恢复 |
| 2026-12-25 | [官方 c1193 电源、驱动绑定与网络时序复验](../xiaomi-umi/evidence/official-c1193-power-network-20261225.md) | 电量计/PON/时钟绑定、充电器缺失、显示探测失败、DHCP 重试和未恢复的设备改动 |
| 2026-12-25 | [官方 c1193 验收改动恢复复核](../xiaomi-umi/evidence/official-c1193-restore-20261225.md) | 重启后恢复模块目录、网络文件和 U-Boot 清单，并与现场备份逐项比对 |
| 2026-12-25 | [官方 c1193 BSP 候选](../xiaomi-umi/evidence/official-c1193-bsp-build-20261225.md) | 充电、PON、显示和网络的主机构建及双槽故障测试 |
| 2026-12-26 | [原生 USB 网络修复](../xiaomi-umi/evidence/umi-usb-ovs-repair-20261226.md) | 物理口与 OVS 地址重复、回程路由及重启后连通性 |
| 2026-12-26 | [Umi c1193 显示与持久 U-Boot 验收](../xiaomi-umi/evidence/uboot-c1193-display-20261226.md) | 面板 reset 修复、Adreno/refgen/msm 兼容、USB/服务/充电节点/PON、Boot 持久启动与回退 |
| 2026-12-26 | [Umi U-Boot 官方 c1275 内核 OTA 转换试验](../xiaomi-umi/evidence/uboot-ota-c1275-20261226.md) | 官方 c1275 包转换、设备端槽生成与确定性发布，真机启动停在 U-Boot Logo |
| 2026-12-26 | [U-Boot c1275 一次性试启动与健康确认](../xiaomi-umi/evidence/uboot-ota-trial-20261226.md) | no-map 请求页驱动、c1275 暖重启确认、无效请求及失败候选回到 current；真实 OTA 事务未验 |
| 2026-12-26 | [fnOS c1193 → c1275 真实 OTA](../xiaomi-umi/evidence/fnos-ota-c1193-c1275-20261226.md) | WebUI 安装官方 c1275、修复 c1193 headers 与 built-in 识别、U-Boot 暂存启动和确认 |
| 2026-12-27 | [全清重刷后的 c1193 首启](../xiaomi-umi/evidence/uboot-clean-c1193-reflash-20261227.md) | Fastboot 清除 userdata 与 sda35、重刷 c1193 和串口首启摘要，管理员初始化及本轮 OTA 未验 |
| 2026-12-28 | [Umi OTA 可靠性验证](../xiaomi-umi/evidence/uboot-ota-reliability-20261228.md) | 全清 c1193 镜像、试启动登记、非空数据卷与官方更新复测 |
| 2026-12-28 | [Umi 试启动回退诊断真机验收](../xiaomi-umi/evidence/uboot-trial-diagnostics-20261228.md) | 仅刷 Boot、稳定 c1275 启动、受控候选和暖复位诊断 |
| 2026-12-28 | [全新系统 WebUI 自动 OTA](../xiaomi-umi/evidence/uboot-webui-ota-autonomous-20261228.md) | 全新系统及首次自动确认 c1275，未挂载数据卷 |
| 2026-12-25 | [官方 c1193 BSP 候选 RAM 验收](../xiaomi-umi/evidence/official-c1193-bsp-ram-20261225.md) | EFI 槽启动、实际花屏、USB 连通性失败和原生恢复状态 |
| 2026-12-25 | [U-Boot UFS PHY 供电所有权复验](../xiaomi-umi/evidence/uboot-regulator-rollback-20261225.md) | 真机 RAM 启动、预启供电 vote 与 UFS/Btrfs 只读摘要 |
| 2026-12-25 | [U-Boot UFS PHY regulator 故障注入](../xiaomi-umi/evidence/uboot-regulator-fault-injection-20261225.md) | 真机第二路 regulator 注入错误、首路新增 vote unwind 与 fnOS 恢复 |
| 2026-12-24 | [Umi 主备 GPT 真机校验](../xiaomi-umi/evidence/uefi-gpt-mirror-20261224.md) | 物理 UFS 双表比对、DMA 停止与同次 RAM EFI 交接 |
| 2026-12-24 | [Umi 4 KiB ESP 主机回读](../xiaomi-umi/evidence/uefi-esp-4kn-20261224.md) | GPT、FAT32、双扇区规格 QEMU EFI 交付 |
| 2026-12-24 | [bank 73 独占与交还复核](research/2026-12-24-umi-bank73-handoff.md) | DXE 可见路由、Linux 采样与主机故障注入 |
| 2026-12-24 | [Umi 物理 ESP 临时封装与停机检查](../xiaomi-umi/evidence/uefi-esp-handoff-20261224.md) | 空 RAM FAT、文件型 ESP 回读、启动前停机故障注入和 QEMU 交付 |
| 2026-12-24 | [Umi UFS 恢复加固与 bank 73 真机 GPT 探针](../xiaomi-umi/evidence/uefi-ufs-bank73-20261224.md) | SMMU 恢复加固、库 73 真机 GPT 读取与 EFI 交接 |
| 2026-12-24 | [Umi UFS DMA 接管与上下文库归属复核](research/2026-12-24-umi-ufs-dma-ownership.md) | 同机型 XNU 接管、厂商与 Mu 接口、DXE 流表回放 |
| 2026-12-24 | [Umi UFS GPT 探针与 ESP 候选](../xiaomi-umi/evidence/uefi-ufs-gpt-ram-20261224.md) | 两种固件主机构建、RAM 镜像和文件型 ESP 回读 |
| 2026-12-24 | [Umi UEFI 固件 DMA 接口核查](research/2026-12-24-umi-uefi-dma.md) | 锁定源码、固件卷及 UFS 映射接入条件 |
| 2026-12-24 | [Umi UEFI MEMRSV 实机审计](../xiaomi-umi/evidence/uefi-memrsv-20261224.md) | v4 诊断帧完整回放，ABL 与 EFI 两棵树的 MEMRSV 均为 0 |
| 2026-12-23 | [Umi UFS DXE 临时启动验证](../xiaomi-umi/evidence/uefi-ufs-device-20261223.md) | 真机 SMMU 接管失败，修正后的主机构建通过 |
| 2026-12-23 | [Umi UFS Qualcomm 兼容路径](../xiaomi-umi/evidence/uefi-ufs-qcom-20261223.md) | 默认与合成上下文配置构建、主机回滚测试通过，真机未验证 |
| 2026-12-23 | [Umi UFS 接管候选构建](../xiaomi-umi/evidence/uefi-ufs-handoff-20261223.md) | 活动链路适配、主机回归与固件卷检查，真机未测 |
| 2026-12-23 | [EFI 关机与 fnOS RAM 启动](../xiaomi-umi/evidence/uefi-power-fnos-20261223.md)、[ESP 原型](../xiaomi-umi/evidence/uefi-esp-prototype-20261223.md) | Umi 关机与根卷启动，及文件型 GPT/FAT32 和 QEMU 交付验证 |
| 2026-12-23 | [UEFI 运行时温复位主机验证](../xiaomi-umi/evidence/uefi-runtime-warm-20261223/host.md)、[RAM 启动](../xiaomi-umi/evidence/uefi-runtime-warm-20261223/device.md)与[复位复核](../xiaomi-umi/evidence/uefi-runtime-warm-20261223/reset.md) | 7.3.10 候选编译、封装回读、QEMU 跟踪及 Umi EFI 温复位 |
| 2026-12-23 | [linux-next 驱动审计与 7.3.10 回移](research/2026-12-23-linux-next-umi.md) | 上游提交、Umi 适用性、首批回移与构建范围 |
| 2026-12-23 | [R-003 关闭：EFI Runtime 冷重启复验](../xiaomi-umi/evidence/uefi-runtime-reset-20261223/device.md) | Umi CSOT 的 7.3.10 候选以 EFI 完成冷重启，覆盖恒等映射路径；虚址转换有主机夹具覆盖 |
| 2026-12-23 | [EFI Runtime 复位首轮](../xiaomi-umi/evidence/uefi-runtime-reset-20261223/first-attempt.md) | Umi 运行时 MMIO 七页与保留区验证通过，EFI 返回后经 Linux 后备路径重启 |
| 2026-12-23 | [RAM2 7.3.10 真机](../xiaomi-umi/evidence/uefi-linux-73-20261223/device.md) | Umi CSOT 临时启动至 PID 1，USB 捕获最终 EFI 表并核对保留区 |
| 2026-12-23 | [RAM2 通用 7.3.y 候选](../xiaomi-umi/evidence/uefi-linux-73-20261223/README.md) | 7.3.10 编译、Umi 候选回读与 DTBO 预检，QEMU 到探针 PID 1 并输出最终 EFI 内存图 |
| 2026-12-23 | [RAM2 真机](../xiaomi-umi/evidence/uefi-linux-ram2-20261223/device.md) | Umi CSOT 从 RAM FAT 经 EFI 进入独立 initramfs，探针 PID 1 通过 USB ACM 回报 |
| 2026-12-23 | [RAM1 真机](../xiaomi-umi/evidence/uefi-linux-ram1-20261223/device.md) 与 [RAM2 对照](../xiaomi-umi/evidence/uefi-linux-ram2-20261223/README.md) | Umi 经 EFI 进入内核，外层 FAT 干扰解包，修正版在 QEMU 进入 PID 1 |
| 2026-12-23 | [UEFI RAM1 从 FAT 启动](../xiaomi-umi/evidence/uefi-linux-ram1-20261223/README.md) | Umi 包离线预检和 QEMU virt 到探针 PID 1 |
| 2026-12-23 | [UEFI v4 动态申请审计](../xiaomi-umi/evidence/uefi-fastrpc-v4-20261223/README.md) | CSOT 退出前 fastrpc 候选窗口与固定区间，未在手机执行 Linux EFI 交接 |
| 2026-12-22 | [UEFI v3 保留区审计](../xiaomi-umi/evidence/uefi-reservations-v3-20261222/README.md) | 两轮 USB 回放，固定元组错误从 4 降到 0，Linux EFI 交接未测 |
| 2026-12-22 | [本地构建计时](research/2026-12-22-build-timings.md) | 热缓存组装与内核构建的时点计时，仅代表记录时条件 |
| 2026-12-20 | [Linux 7.3.10 fnOS 硬件扩展精简](../xiaomi-umi/evidence/kernel-7.3-fnos-simplified-20261220/README.md) | 可选扩展省略与主机增量验证 |
| 2026-12-20 | [Linux 7.3.10 fnOS 补丁栈拆分与精简评估](../xiaomi-umi/evidence/kernel-7.3-fnos-series-20261220/README.md) | 拆分等价性、主机增量编译及 NAS 模块包验证、隔离精简候选对象编译 |
| 2026-12-19 | [Linux 7.3.10 原生 fnOS 兼容栈迁移](../xiaomi-umi/evidence/kernel-7.3-fnos-20261219/README.md) | TRIM、Btrfs、MD 私有兼容栈重基与主机验证 |
| 2026-12-19 | [Linux Stable 7.3.y 迁移主机记录](../xiaomi-umi/evidence/kernel-7.3-20261219/README.md) | 7.3.9 lab 开发构建与 TRIM 适配审计 |
| 2026-12-11 | [fnOS ISO 来源与 WebDAV 证据勘误](reviews/2026-12-11-fnos-iso-webdav-corrections.md) | ISO 来源锁职责与默认 donor 边界、WebUI 开启后状态的限定 L3 结果 |
| 2026-12-10 | [WP-09/WP-10 进度快照](research/2026-12-10-wp09-wp10-progress.md) | 2026-12-10 时点刷写与服务验收进度，现行状态见能力表 |
| 2026-12-09 | [fnOS ARM UEFI ISO 用户态素材盘点](research/2026-12-09-fnos-uefi-iso-userland.md) | 已锁定安装 ISO 中 `trimfs.tgz` 的只读用户态与敏感状态清点 |
| 2026-12-07 | [文档治理审计](reviews/2026-12-07-docs-governance-audit.md) | 全仓文档与代码、CI、托管状态的一致性 |
| 2026-12-07 | [小米 10 基线能力矩阵](research/2026-12-07-umi-baseline-capability-matrix.md) | 治理前设备 README 的能力表原文，含外部 Debian 基线 |

## 迁移

| 日期 | 记录 | 范围 |
| --- | --- | --- |
| 2026-12-07 | [迁移报告](../architecture/migration-report.md) | 迁移时点的主机侧验证结果 |
| 2026-12 | [迁移审计](../architecture/migration-audit.md) | 迁移前后的结构与来源审计，文件未记录具体日期 |

## 真机与构建证据

| 日期 | 记录 | 范围 |
| --- | --- | --- |
| 2026-12-28 | [U-Boot 独立构建与官方 ISO 复核](../xiaomi-umi/evidence/uboot-official-iso-20261228.md) | 主机构建、原版 ISO 引导文件勘误及 QEMU 交接 |
| 2026-12-28 | [Umi U-Boot 触控菜单构建](../xiaomi-umi/evidence/uboot-touch-20261228.md) | ARM64 构建、DTBO 预检与点按逻辑测试 |
| 2026-12-28 | [Umi U-Boot 横屏触控与按键](../xiaomi-umi/evidence/uboot-touch-landscape-20261228.md) | CSOT 横屏与实体键的 RAM 验收，触控结果见更正 |
| 2026-12-28 | [Umi 横屏触控验收更正](../xiaomi-umi/evidence/uboot-touch-correction-20261228.md) | 触控无响应 |
| 2026-12-28 | [Umi 横屏菜单触控复测](../xiaomi-umi/evidence/uboot-touch-boost-20261228.md) | 升压供电修正后的真机点按与拖动取消 |
| 2026-12-27 | [c1275 启动日志全量分诊](../xiaomi-umi/evidence/c1275-full-log-triage-20261227.md) | priority 3/4 全量启动日志分类、设备健康复查与未决内核/服务告警 |
| 2026-12-27 | [全新 U-Boot 镜像刷写的 sparse 零块故障](../xiaomi-umi/evidence/uboot-fresh-flash-sparse-incident-20261227.md) | 首次完整写入后 c1193 Image 摘要不符；定位 DONT_CARE 遗留字节并修复为 RAW-only；管理员首设协议授权与实际 OTA 尚待完成 |
| 2026-12-25 | [Umi Boot 内置 fnOS](../xiaomi-umi/evidence/uefi-boot-contained-20261225.md) | 候选构建通过，真机启动未达到 fnOS 判据 |
| 2026-12-25 | [Umi Boot 对照与 DTB 复核](../xiaomi-umi/evidence/uefi-boot-control-20261225.md) | 对照启动位置未知，原生 DTB 的主机覆盖检查通过 |
| 2026-12-24 | [Umi SMMU v2 与 QRTR 复测](../xiaomi-umi/evidence/uefi-survey-v2-20261224-qrtr.md) | 两份 CRC 通过，USB、SSH、HTTP 恢复，等待网络超时 |
| 2026-12-24 | [Umi fnOS 登录与 OVS 重试](../xiaomi-umi/evidence/uefi-survey-v2-20261224-retry.md) | 第四张照片与串口记录，多用户目标已到达，网络仍异常 |
| 2026-12-24 | [Umi SMMU v2 启动后续](../xiaomi-umi/evidence/uefi-survey-v2-20261224-followup.md) | 三张照片与同次串口回放，确认 OVS 启动超时 |
| 2026-12-24 | [Umi SMMU v2 调查镜像](../xiaomi-umi/evidence/uefi-survey-v2-20261224.md) | EFI 进入 fnOS systemd，调查帧待取回 |
| 2026-12-23 | [Umi SMMU 只读调查](../xiaomi-umi/evidence/uefi-smmu-survey-20261223.md) | 固件构建通过，真机日志完整帧校验失败 |
| 2026-12-22 | [Umi 7.3 CSOT OTA 实测](../xiaomi-umi/evidence/ota-20261222-1011-1202/README.md) | 1.2.1011 升级至 1.2.1202 的分区、硬件与耗时记录 |
| 2026-12-22 | [Umi CSOT VA-API 与 WebDAV](../xiaomi-umi/evidence/vaapi-webdav-20261222.md) | 1080p H.264 逐帧比较与 WebDAV 运行时观察 |
| 2026-12-21 | [TRIM 卷登记与应用安装回归](../xiaomi-umi/evidence/trim-volume-20261221.md) | Boot 局部更新，CoreMark 安装与启动的限定 L3 结果，隔离 QEMU 权限回归 |
| 2026-12-21 | [原生镜像无线与启动验收](../xiaomi-umi/evidence/native-radio-20261221.md) | 配对、校时后 Wi-Fi 与充电状态的限定观察 |
| 2026-12-21 | [Umi 蓝牙配对与启动检查](../xiaomi-umi/evidence/radio-pairing-20261221.md) | 私有地址 Boot 的配对绑定与启动观察 |
| 2026-12-15 | [Umi 固定 PD 充电长测](../xiaomi-umi/evidence/charging-fixed-long-20261215/README.md) | Linux 6.18.68 上固定 5 V / 3 A 合约持续 3320.188 秒，PPS 与充电阈值未验证 |
| 2026-12-14 | [Umi 原生有线充电短测](../xiaomi-umi/evidence/charging-fixed-short-20261214/README.md) | 有线输入与电池净充电的 180 秒限定 L3 观察；PD 合约、充电阈值和 OTG 仍未验证 |
| 2026-12-09 至 2026-12-10 | [fnOS UEFI ISO 用户态全量刷写与串口验收](../xiaomi-umi/evidence/fnos-uefi-iso-boot-20261209/README.md) | 早期有挂载、SSH、TLS 依赖服务及 Docker 首启失败。全量刷入 `d64d056` 后，SSH 首登创建 home、WebDAV 启动及 TLS 证书身份检查通过限定 L3，配置存储后的 Docker 在该包上未验证 |
| 2026-11-26 | [Btrfs P0 RAM 验收](../xiaomi-umi/evidence/btrfs-p0/README.md) | Linux 6.18.60 的 Btrfs 内核支持与 RAM 启动 |
| 2026-12-02 | [OTA 观察](../xiaomi-umi/evidence/ota-20261202/README.md) | 原生 fnOS 混合包 OTA 的单次观察 |
| 2026-12-04 | [UEFI 入口探针](../xiaomi-umi/evidence/uefi-entry-probes-20261204/README.md) | 实验性 EDK2 的入口探测 |
| 2026-12-04 | [UEFI 包装器](../xiaomi-umi/evidence/uefi-wrapper-20261204/README.md) | 实验性 EDK2 的包装器测试 |
| 2026-12-07 | [官方 ARM ISO 静态审计](../xiaomi-umi/uefi/official-arm-iso-audit.md) | 官方安装 ISO 的静态检查，文件未记录日期，此为收录日期 |

## 外部历史

| 日期 | 来源 | 范围 |
| --- | --- | --- |
| 2026-11-26 | `Ben8368/fnnas` 的 Release | 迁移前内核与原厂 DTBO 的发布记录，不是本仓库 Release |
| 2026-09-27 | `misaka-link/umi-linux` 的 `v2026-09-27` | 外部 Debian 硬件与引导基线 |

## 已退役固件

提交 `c0ec217b7afb00d131a772dd7b8e353ecb2f2e67` 保留退役前的 EDK2 源码、来源锁与原许可。真机证据仍在上方索引，机外日志与产物沿用既有证据归档。

- 内存、复位与交接的历史结论来自该 EDK2 构建。U-Boot 仍须以自己的 working FDT、保留内存和冷启动结果验收。
- 历史 UFS 双 GPT 校验、DMA 停机与 RAM FAT 交接覆盖一次组合试验。物理 ESP 和持久安装仍无该实验的真机证据。
- 重放步骤可用 `git show c0ec217b7afb00d131a772dd7b8e353ecb2f2e67:docs/archive/README.md` 查看。
