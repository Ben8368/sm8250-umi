# 小米 10 基线能力矩阵（迁移时点记录）

日期：2026-12-07
范围：原样迁入 `docs/xiaomi-umi/README.md` 在文档治理重构前的“当前状态”表和“基线能力矩阵”（原第 50–61、65–105 行），仅调整相对链接。标明 Debian 13 与 Linux 6.18.60 的条目来自外部 `misaka-link/umi-linux` 基线，不是本项目验证。本记录不是现行状态，现行状态见[能力表](../../xiaomi-umi/capabilities.md)。

当时记录与 2026-12-07 核实的差异见[审计 D-08 至 D-12](../reviews/2026-12-07-docs-governance-audit.md)：电量上限脚本默认值为 75/70 而非 70/65，且原生镜像未见安装；GPU 超频档是否进入最终 DTB 为 UNKNOWN。

---
### 当前状态（分开记录）

| 范围 | 状态 |
|---|---|
| 内核 / 显示 / USB | CSOT 60/90 Hz 有 RAM 探针与原生安装记录；默认发布档位 `csot-90` |
| 原生 fnOS 用户态 | 完整包刷写、WebUI、存储与重启恢复已有真机记录 |
| OTA | 仅观察到 `1.1.31 → 1.2.1202` 混合包后继续启动 Umi 内核；其他组合另验 |
| 实验内核 `lab-60` / `lab-90` | PD/PPS/NFC 已集成，目标 fnOS 上仍需分别验收 |
| 原生 `csot-90-touch` 本地候选 | ST FTS 驱动和多点输入路径已接入，触摸事件、显示兼容与恢复待真机验证 |
| 原生 `csot-90-audio` 本地候选 | 双扬声器及内置双麦的驱动与 ALSA 路由已接入，播放、录音和恢复待真机验证 |

细节见 [发布状态](../../xiaomi-umi/release.md)、[原生 OTA](../../xiaomi-umi/native-ota.md)、[实验配置](../../../devices/xiaomi/umi/kernel/csot/README.md)。

## 一、基线能力矩阵（现有硬件支持情况）

以下按默认发布配置与可选实验配置分别列出能力和验证状态。除特别标注外，目标系统为 Debian 13 + Linux 6.18.60；这些结果不代表 fnOS 用户态已集成。

### ✅ 已验证可用

| 子系统 | 状态 |
|---|---|
| **CPU / 内存** | 8 核（4×A55 1.80 GHz + 3×A77 2.42 GHz + 1×A77 2.84 GHz）+ LPDDR5。内核默认 `schedutil`，可按用户态策略覆盖 |
| **UFS 存储** | 整盘可用，`resize2fs` 后可将 `userdata`（`/dev/sda34`）全部空间提供给系统 |
| **WiFi（QCA6390 / ath11k）** | **WiFi 6（802.11ax，2.4/5 GHz）**，`wlan0`，支持修改 MAC |
| **USB 有线网卡（NCM）** | 插上电脑即出网卡，**Windows 免驱**（自带 `usbncm.inf`），设备侧 `172.16.42.1`，实测 **426 Mbps** |
| **USB 串口控制台（ACM）** | 同一根 USB 线提供串口（115200）。当前镜像在串口首次设置 root 密码，之后凭密码登录。`v2026-09-27` 基线镜像支持免密串口。 |
| **GPU（Adreno 650）** | `/dev/dri/renderD128` + `card1`；**Vulkan 1.3**（Turnip）、**OpenGL 4.6 Core**、**GLES 3.2**；支持 devfreq 多档调频 |
| **视频编解码（Venus）** | `/dev/video0`（解码）+ `/dev/video1`（编码）；**H.264 / HEVC 硬解、H.264 硬编**（NV12）；适合 NAS 媒体转码场景 |
| **电池 / 充电保护** | PM8150B 电量计 + SMB2 充电器；电量可读、**充电区间滞回可控**（默认充到 70% 停、掉到 65% 复充，适合长插电 NAS） |
| **屏幕显示（CSOT）** | 原生 DRM/DSI 显示，1080×2340 @ **60 Hz 或 90 Hz**（构建时选择）；两档均已在 CSOT 真机 Fastboot RAM 启动，看到横屏控制台。显示适配参考 [`colorgarden/umi-mainline`](https://github.com/colorgarden/umi-mainline) |
| **屏幕息屏** | 原生显示版屏蔽历史 GPIO `panel-off` 服务，使用 `consoleblank=60` 关闭控制台显示，避免旧服务抢占面板 |
| **Docker / 容器** | 内核选项完备（含 AppArmor 进 `CONFIG_LSM`） |
| **异常兜底** | `umi-bcb-early` 写 `misc` 分区，异常重启/崩溃自动落 TWRP；开机自动采集诊断快照到 `/data/diag/` |

### 🧪 可选实验内核（非默认发布配置）

| 能力 | 状态 |
|---|---|
| **有线固定 PD / BQ25970 PPS** | 实验 DTS 与内核驱动已集成；目标机的 PD/PPS 保护、温度与恢复行为尚待验收 |
| **充电泵硬件 watchdog** | PPS 驱动使用 BQ25970 的 30 秒硬件计时器；主机回归覆盖超时锁存读取需返回 `-ETIME`。目标机上的超时、停止和恢复尚未验证；不是系统 watchdog 或 SMB5 bark 中断 |
| **NFC（SN100T）** | 实验配置接入 I²C1 与 Linux NFC/NCI；读取实体 MIFARE 卡的记录来自参考设备，目标机上的完整 NFC 使用流程尚待验收 |

### ❌ 当前未启用 / 已知限制

| 能力 | 原因 |
|---|---|
| **蜂窝基带** | `csot-90-touch-audio-lte` 候选已接入 SDX55M 启动和 IPv4 数据会话；诊断可报告 LTE/NR 信号与 NR 模式偏好，另有仅到下次断电的显式 NR 偏好启用命令。蜂窝数据与 NR 均待真机验收。通话、短信无验收记录。**基带分区严禁擦除** |
| **触摸屏** | 默认未启用；ST FTS 已接入 `csot-90-touch` 及整合候选，待真机验证 |
| **摄像头 / 指纹 / 红外** | 当前未启用 |
| **板载音频** | 默认未启用；双扬声器和内置双麦已接入 `csot-90-audio` 及整合候选 |
| **NFC** | 仅集成在可选实验内核，默认发布配置未启用 |
| **USB Host（外接硬盘 / 键鼠）** | 原生 CSOT 配置使用 Type-C 自动切换 USB 2.0 角色。原生 NCM/ACM 服务随设备控制器启停。外接盘读取和切回 NCM/ACM 仍待真机往返验收。见 [USB 验收步骤](../../flash-acceptance.md#usb-host-与设备模式往返)。 |
| **休眠 / 深度待机** | 主动 mask `sleep/suspend` 与关闭 WiFi 省电，保障 NAS/服务器 7×24 在线 |
| **GPU 超频档过热保护** | 基线超频至 800/900 MHz 时无 GPU cooling device 降频保护；NAS 长跑建议保持原厂 587 MHz 或做好散热 |
