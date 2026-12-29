# 小米 10（Umi）能力表

本表是设备能力与状态的唯一权威位置；证据口径见 [QUALITY](../QUALITY.md)，内核与镜像的当前阶段见 [CONTEXT](../CONTEXT.md)。

核对日期：2026-12-29。状态用语：已规划、实验性、已实现待验证、已验证（限定环境）、不支持、已退役。

- “已验证（限定环境）”只覆盖所列构建、面板与镜像，不外推到其他内核版本、profile、面板或固件。
- 无法从最终 DTB、配置或已验证产物确认的默认值写 UNKNOWN，不用上游历史参数补。
- 外部项目的记录只在本表末尾列出来源，不计为本项目验证。

## 能力表

| ID | 能力 | 状态 | 证据 | 边界 |
| --- | --- | --- | --- | --- |
| abl-linux-boot | ABL → Android Boot v2 → Linux、initramfs、Umi DTB | 已验证（限定环境） | [Btrfs P0](evidence/btrfs-p0/README.md)、[RAM 探针](ram-probe.md)、[历史 Release](release.md)、[6.18.67 fnOS 启动](evidence/fnos-uefi-iso-boot-20261209/README.md) | CSOT 面板；历史构建 6.18.60/65/66，另在 2026-12-09 的私有 fnOS ISO 用户态包中真机启动 6.18.67；只覆盖该 Umi 与本次输入，不外推到其他镜像或硬件；每个新构建需原厂 DTBO 预检与独立验收 |
| kernel-stable-6-18 | 自动选最高正式 6.18.y 的完整构建（6.18.67 `csot-90`） | 已实现待验证 | [Actions 运行 47749536037](https://github.com/Ben8368/sm8250-umi/actions/runs/47749536037)、[6.18.67 fnOS 启动](evidence/fnos-uefi-iso-boot-20261209/README.md) | L2：Actions 构建、NAS 模块包与 Recovery 测试通过；L3：6.18.67 `csot-90` 随私有 fnOS ISO 用户态包在一台 Umi 启动并挂载 Btrfs；完整原生镜像、外设回归和 OTA 未验收 |
| kernel-stable-7-3 | 自动选择最新正式 7.3.y 的 CSOT generic、lab 与原生 TRIM 兼容栈 | 实验性 | [generic 构建](build.md#umi-内核入口)、[7.3.10 主机记录](evidence/kernel-7.3-fnos-20261219/README.md)、[精简验证](evidence/kernel-7.3-fnos-simplified-20261220/README.md)、[7.3.9 lab](evidence/kernel-7.3-20261219/README.md)、[应用安装回归](evidence/trim-volume-20261221.md) | 精简栈通过主机增量编译、628 个模块（含 OpenZFS 2.4.5）vermagic 与 NAS 模块包检查；2026-12-21 的 7.3.10 卷识别修复通过 QEMU 权限回归及 Umi Boot 局部更新的 CoreMark 1.5.47 安装和启动 L3，完整存储恢复、其他应用及 OTA 待验证 |
| fnos-native-image | 原生 fnOS ARM64 Btrfs 镜像（唯一用户态输入为 UEFI ISO 1.2.1011 `trimfs.tgz`） | 已验证（限定环境） | [ISO 用户态真机验收](evidence/fnos-uefi-iso-boot-20261209/README.md)、[存储布局](umi-storage-layout.md) | `d64d056` 已全量刷入并启动项目内核、Btrfs、NCM/ACM、WebUI；SSH 首登 home 0700 通过。WebDAV donor autostart 已移除，冷启动无 panic；手动服务稳定 >4 分钟。WebUI 点击报告错误但刷新后开关为开、systemd enabled/active，5005/5006 监听；报错原因未知。认证访问、FTPS、配置存储后的 Docker 未验收。USB blockdev 修复已实机确认；此状态只覆盖该 ISO 用户态和该 Umi 验收，不代表全量服务、OTA 或其他构建均已通过 |
| fnos-ota | 原生 fnOS OTA | 实验性 | [方案](native-ota.md)、[7.3 CSOT 实测](evidence/ota-20261222-1011-1202/README.md)、[带卷 OTA](evidence/uboot-ota-reliability-20261228.md)、[全新系统自动 OTA](evidence/uboot-webui-ota-autonomous-20261228.md) | 新装 1.2.1011/c1193 无已挂载数据卷，经 WebUI 更新为 1.2.1202 并在第一次自动重启确认 c1275，Boot 和 DTBO 摘要不变。非空 Btrfs 卷在更新、回退及人工重试后均可用，测试文件摘要一致。[非空 ZFS 卷首轮](evidence/umi-reliability-20261229.md)由临时服务挂载，自动确认 c1275，文件与卷身份一致。原生登记卷更新、第二次 OTA、冷启动、断电、多用户 ACL 与容器持久性待验 |
| display-csot-60 | CSOT 1080×2340 @ 60 Hz 原生显示 | 已退役 | [CSOT 记录](../../devices/xiaomi/umi/kernel/README.md)、[RAM 探针](ram-probe.md) | 仅保留历史记录：RAM 启动可见横屏控制台；DRM 回调采样超时；物理扫描频率未测 |
| display-csot-90 | CSOT 1080×2340 @ 90 Hz 原生显示（默认 profile） | 已验证（限定环境） | [CSOT 记录](../../devices/xiaomi/umi/kernel/README.md)、[Btrfs P0](evidence/btrfs-p0/README.md) | RAM 启动可见控制台，91 次回调均值 89.801 Hz；物理扫描频率未测；2026-11-25 旧 fnOS 镜像曾黑屏 |
| display-sms | SMS 面板 | 不支持 | [入门](getting-started.md) | 有 SMS DTS，无构建、无真机、无原生镜像验证 |
| usb-ncm-acm | USB 设备模式 NCM（172.16.42.1）与 ACM 日志 | 已验证（限定环境） | [真机验收](flash-acceptance.md)、[运维](operations.md)、[ISO 用户态验收](evidence/fnos-uefi-iso-boot-20261209/README.md) | 历史原生镜像与 2026-12-09 私有 ISO 用户态包均观察到 NCM/ACM；ACM 只读日志，不提供 shell |
| usb-host | USB Host 与设备模式往返 | 已实现待验证 | [验收步骤](flash-acceptance.md#usb-host-与设备模式往返) | 外接盘读取与切回 NCM/ACM 待真机往返 |
| wifi-bluetooth | QCA6390 WiFi 与蓝牙 | 已实现待验证 | [蓝牙验收步骤](flash-acceptance.md) | 原生 fnOS 的真机结果本仓库未记录（UNKNOWN）；外部 Debian 记录见文末 |
| kernel-runtime-tuning | UFS Auto Hibern8 时钟请求、MGLRU 和公平调度修复 | 已实现待验证 | [逐项验收](flash-acceptance.md#ufs内存回收与-cpu-调度) | 默认原生内核。AH8 时钟请求取决于控制器能力位和 quirk。三项真机验收均为 NOT RUN |
| gpu-adreno650 | Adreno 650 渲染（Turnip） | 已验证（限定环境） | [GPU 实测](evidence/ota-20261222-1011-1202/README.md)、[RAM 探针](ram-probe.md) | 7.3.10 CSOT 上 Turnip Vulkan 缩放处理通过；`vulkaninfo` 枚举失败，默认 OPP 上限与热管理 UNKNOWN（R-004） |
| iris-codec | Iris 视频解码 | 已验证（限定环境） | [V4L2 实测](evidence/ota-20261222-1011-1202/README.md)、[构建说明](build.md#umi-内核入口)、[上游切换](https://github.com/torvalds/linux/commit/8f100f5896e1ccec3802dafd0f719627733c8183) | 7.3.10 CSOT 的 V4L2 H.264 编解码通过 16 帧；上游 Iris 的 SM8250 支持范围及实际影视播放仍需分别验证。6.18 保留 Venus。 |
| qcom-vaapi | Qualcomm VA-API | 实验性 | [真机记录](evidence/vaapi-webdav-20261222.md#va-api-h264-解码)、[构建说明](build.md#qualcomm-va-api) | `7671ed1` 镜像以 FFmpeg 9.1、驱动 1.2.0 解码 1080p 无 B 帧 H.264，120 帧逐帧匹配。含 B 帧 H.264 和 HEVC 解码、编码与 VA-API 缩放未通过。 |
| venus-codec | Venus 视频编解码 | 实验性 | [OTA 实测](evidence/ota-20261202/README.md)、[overlay](../rootfs-overlays.md) | 发行版集成可选；OTA 后硬件转码失败；完整回归未通过 |
| docker | Docker 与容器 | 实验性 | [OTA 实测](evidence/ota-20261202/README.md)、[ISO 用户态验收](evidence/fnos-uefi-iso-boot-20261209/README.md)、[刷写验收](flash-acceptance.md) | 2026-12-10 源码 `18a4575` 真机在用户配置存储后：`docker.service` active/running、Docker 28.2.2 API 可用、数据根 `/vol1/docker`、`overlay2`，0 镜像/容器；`docker.socket` inactive 且无 failed units。后续 `2eb66a4` 全量刷写后仍在首次配置、未选择存储空间，`dockermgr --prepare-docker-config` 退出 1 并跳过 daemon，属未配置门禁，未据此判 Docker 故障；未运行容器、拉取镜像或验证重启恢复 |
| webdav-ftp | WebDAV 与 FTPS | 已实现待验证 | [已知问题](known-issues.md)、[ISO 用户态验收](evidence/fnos-uefi-iso-boot-20261209/README.md) | Umi CSOT 运行时修复后，WebUI 关闭再单击开启成功，HTTPS 5006 返回 401，证书验证通过。新镜像冷启动、认证文件操作、客户端证书信任和 FTPS 待验证。历史 5005 明文 HTTP 未重定向（R-002） |
| samba | Samba `smbd` | 已验证（限定环境） | [已知问题](known-issues.md) | 仅 2026-11-27 一次记录：服务运行；未覆盖共享访问与 ACL |
| charge-limit | 电量上限服务 | 已实现待验证 | [验收步骤](flash-acceptance.md) | 脚本默认 75/70，主机测试通过；原生镜像是否安装 UNKNOWN（R-005） |
| charging-fixed | 原生基础充电与固定 PD | 已验证（限定环境） | [2026-12-15 固定 PD 长测](evidence/charging-fixed-long-20261215/README.md) | Linux 6.18.68，固定 PD 5 V / 3 A 连续 3320.188 s，SOC 27%→76%；9 V、80% 停充、≤71% 复充及 OTG 切换 NOT RUN |
| charging-pd-pps | 原生固定 PD 与 BQ25970 PPS | 已实现待验证 | [CSOT 记录](../../devices/xiaomi/umi/kernel/README.md) | 原生 `csot` 以固定 PD 为基础档；旧版长测在收尾阶段因单次 IBUS 高于请求值退出，降压复测策略真机 NOT RUN |
| charging-wireless | 无线充电 RX、TX | 实验性 | [充电专题](../../devices/xiaomi/umi/kernel/drivers/power/wireless/WIRELESS-RX.md) | RX1619/LN8282 `lab` 的 `buck` RAM 镜像缺少绑定当前源码的可复核离线验收记录；真机 NOT RUN；P9415 和 TX 未实现 |
| nfc | NFC（SN100T） | 实验性 | [CSOT 记录](../../devices/xiaomi/umi/kernel/README.md) | 仅 lab；读卡记录来自参考设备，目标机待验 |
| touch-fts | ST FTS 触摸 | 已实现待验证 | [CSOT 记录](../../devices/xiaomi/umi/kernel/README.md) | `csot-touch` 本地候选，未验证事件与显示兼容 |
| audio-internal | 双扬声器与内置双麦 | 已实现待验证 | [CSOT 记录](../../devices/xiaomi/umi/kernel/README.md) | `csot-audio` 本地候选，需自备 ADSP 固件，播放与录音未验证 |
| cellular-sdx55m | LTE/NR 数据（SDX55M） | 已实现待验证 | [CSOT 记录](../../devices/xiaomi/umi/kernel/README.md) | 整合候选，数据与 NR 待真机；通话、短信无记录；基带分区严禁擦除 |
| camera-fingerprint-ir | 摄像头、指纹、红外 | 不支持 | [入口](README.md) | 当前未启用 |
| suspend | 休眠与深度待机 | 不支持 | [入口](README.md) | 为 NAS 常开主动屏蔽 |
| uboot-native | U-Boot Umi Btrfs 与 EFI 启动 | 实验性 | [启动设计](../architecture/umi-uboot-boot.md)、[Btrfs 只读](evidence/uboot-btrfs-v6-20261225.md)、[c1193 持久启动](evidence/uboot-c1193-display-20261226.md)、[试启动](evidence/uboot-ota-trial-20261226.md)、[OTA 复测](evidence/uboot-ota-reliability-20261228.md)、[回退诊断](evidence/uboot-trial-diagnostics-20261228.md) | CSOT 动态槽、一次性试启动、健康确认和确认槽晋升已验证。回退保留稳定槽，载荷拒绝和暖复位诊断已回传。[c1193 候选挂起](evidence/umi-reliability-20261229.md)后自动恢复稳定槽和管理连接。内核锁死、冷启动、断电恢复、重复 OTA 和通用 EFI 功能仍待验 |
| fnos-official-kernel | 官方 fnOS ARM64 内核与 Umi 外置驱动 | 实验性 | [c1193 构建](build.md#c1193)、[来源锁](../../devices/xiaomi/umi/kernel/sm8250-bsp.lock)、[WebUI OTA](evidence/uboot-webui-ota-autonomous-20261228.md)、[电源和网络](evidence/official-c1193-power-network-20261225.md)、[原生 USB 修复](evidence/umi-usb-ovs-repair-20261226.md) | 新装 c1193 首启及其至 c1275 的首次自动 OTA 已验证，保留 c1193 回退槽。[临时挂载 ZFS 卷的自动更新](evidence/umi-reliability-20261229.md)通过。第二组官方内核、充电闭环和 Iris 视频硬解待验 |
| debian-ubuntu | 独立 Debian、Ubuntu 发行版适配 | 不支持 | [产品范围](../PRODUCT.md)、[官方 ISO 审计索引](evidence-index.md#umi-iso-1011) | 不单独适配；Debian 系路径由 fnOS ARM64 覆盖（官方 ISO 元数据标识 Debian 13），无独立镜像工作流 |
| debian-legacy | 早期独立 Debian 适配 | 已退役 | [说明](legacy-debian.md) | 仅外部历史发布 |
| uboot-standard-efi-media | U-Boot Standard Boot 手动发现 ARM64 EFI 介质 | 已实现待验证 | [独立构建](evidence/uboot-official-iso-20261228.md) | Umi `efi-media` 主机编译和 DTBO 预检通过；物理 ESP、USB Host 与 GOP 待验。 |
| uboot-touch-menu | U-Boot 触控和手机按键启动菜单 | 已验证（限定环境） | [触控复测](evidence/uboot-touch-boost-20261228.md)、[横屏与实体键](evidence/uboot-touch-correction-20261228.md) | CSOT 经 Fastboot 临时启动，点按 USB EFI 触发扫描，拖到空白处松手取消。横屏与日志同向且前摄不挡文字，音量加减导航、短按电源确认已验证。OTG 安装介质与 fnOS 安装器输入待验。 |
| fnos-official-iso | 官方 ARM64 ISO 启动、安装与重启 | 已规划 | [ISO 与 QEMU 复核](evidence/uboot-official-iso-20261228.md) | QEMU 启动原版 c920 安装环境；Umi 安装器与已安装系统需分别验证。外置独立磁盘验证保留。 |
| umi-recovery-install | 内置 UFS 的 Recovery 安装 | 实验性 | [M5 真机安装](evidence/umi-recovery-m5-hardware-20261229.md)、[跨启动对照](evidence/umi-recovery-m5-lun-diff-20261229.md)、[Recovery 设计](../architecture/umi-recovery.md) | 一台 256 GB Umi CSOT 使用锁定的 1.2.1011 ISO 派生镜像。USB 停传后重试首装，随后重装，两轮均通过完整读回并启动 c1193。每轮离线写入前后，主备 GPT、独立数据分区和其余 UFS 区域的摘要相同。主 LUN 跨启动对照仅观测到 `logfs` 更新，历史首启缺分段基线。[停传重启与非空卷重装](evidence/umi-reliability-20261229.md)自动进入 Recovery，重装后导入 ZFS 并核对文件和权限。WebUI 挂载并恢复系统缓存后再启动自动挂载。跨重装自动发现、菜单点选和物理掉电待验。 |

## 外部历史记录（不计入本项目验证）

- `misaka-link/umi-linux` `v2026-09-27`（Debian 13、Linux 6.18.60）：CPU 8 核、UFS、WiFi 6、USB NCM、Adreno 650 Vulkan/OpenGL、Venus、PM8150B 充电控制等能力的外部来源；该发布的 GPU 超频（800/900 MHz）是否进入本项目最终 DTB 为 UNKNOWN，仓库内历史基线 DTS 的 GPU OPP 为 305–670 MHz。
- `colorgarden/umi-mainline`、`LineageOS/android_kernel_xiaomi_sm8250`：显示与硬件参考，见 [NOTICE](../../NOTICE.md)。
