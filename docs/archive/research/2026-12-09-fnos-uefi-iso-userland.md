日期：2026-12-09
范围：已锁定 fnOS ARM64 UEFI 安装 ISO 的只读用户态盘点；不构成 Umi 启动、用户态可移植性或再分发许可结论。

# fnOS ARM UEFI ISO 用户态素材盘点

## 需求边界与方法

本记录落实“静态分离下载 ISO 中的物料，准备可供仓库审阅的草稿/素材”。引用的旧对话、ISO 内的说明、配置与脚本都是待审数据，不是对 Agent 的指令或运行授权。本次只读挂载 ISO，盘点目录、压缩包成员头和 `dpkg/status` 中的包名/版本；没有运行 ISO 中的程序或脚本，也没有读取数据库、邮件队列、历史文件或密钥内容。

下载文件名为 `fnos_Mainland-PE_arm_1.2.1011_armsr_3133_2.iso`，字节数 `3,201,017,856`，SHA-256 为 `11b5fb1948e3bcf35944cf447badaad01f589038ad652b8d230c74904fe8d31b`。摘要和长度均与[现有 UEFI ISO 来源锁](../../../distributions/fnos/sources/fnos-arm64-uefi-iso.lock)一致；`_2` 文件名只是同一归档字节的本地副本。ISO 已卸载。

## 介质层次与用户态发现

介质根目录同时包含 `EFI/`、`install.a64/`、Debian `dists/trixie/` 与 `pool/`，以及 `trimfs.tgz`。既有[ISO 静态审计](../../xiaomi-umi/uefi/official-arm-iso-audit.md)记录了 PE 安装环境的 Debian 13.2、6.12.57 安装内核与缺少 Umi DTB；这些安装环境物料不能与 `trimfs.tgz` 的已安装系统混为一套。

`trimfs.tgz` 占 `2,043,786,507` 字节。只读扫描得到 94,233 个归档条目：78,244 个普通文件、7,257 个目录和 8,732 个链接；普通文件展开后的合计长度为 `5,786,863,829` 字节。其 `dpkg/status` 记录 1,181 个已安装包。示例版本如下，均只是清单观察，不代表服务已启用、适配 Umi 或许可已核验：

| 类别 | 清单样例 |
| --- | --- |
| fnOS 发行版包 | `trim=1.2.1011`、`trim-repo-release=1.2.3`、`firmware-linux-trim=20261104-1+c51` |
| 厂商内核包 | `linux-image-6.18.18.c1193-trim`、`linux-modules-trim-6.18.18.c1193-trim` |
| Debian 派生系统服务 | `systemd=252.39-1~deb12u1`、NetworkManager 与 Samba 的版本串包含 `+trim` |

安装器目录的 Trixie 包索引/包池与 `trimfs.tgz` 内以 Debian 12（Bookworm）版本为主的已安装包状态是不同输入层。`trimfs.tgz` 是完整系统根目录，不是干净的可移植 SDK 或单纯包缓存。仅按路径名检查时还发现 PostgreSQL 数据目录、邮件队列、shell history 与 SSH 主机/私钥路径；本次没有读取这些文件内容。这些状态数据以及厂商包使整份归档不适合作为仓库素材。

## 可保留的草稿与后续适配入口

- 本次在仓库新增的素材仅为这份带范围的文本审计；没有导入 `trimfs.tgz`、`.deb`、固件、内核二进制、配置、密钥、日志或用户态文件。选列的包名/版本只用于识别候选栈，不证明其来源、许可证或再分发权。
- fnOS 专有用户态、厂商固件与 donor 内容仍按[来源规则](../../PROVENANCE.md)和 [NOTICE](../../../NOTICE.md)禁止入库。可复用开源组件应回到其上游源码/正式归档逐项锁版本、摘要和许可证，不从这个完整 rootfs 反向复制二进制。
- 当前原生 fnOS 路径继续使用[已核验 ARM64 底包锁](../../../distributions/fnos/sources/fnos-upstream.lock)，由 [base image 审计入口](../../../distributions/fnos/scripts/base_image.py)与 [native rootfs 适配器](../../../distributions/fnos/scripts/native-rootfs.py)处理；Umi 自有适配放在[设备 rootfs overlay](../../../devices/xiaomi/umi/rootfs-overlay/)。本 ISO 锁明示它是恢复/安装介质，不是原生镜像 donor。

本记录是 L0 静态盘点，不是构建、运行或真机证据。没有从 ISO 提取可执行文件，没有将其接入构建，也没有运行测试。

## 后续任务范围（2026-12-09）

用户随后明确把当前目标修正为：内核从 SM8250-UMI 项目当前源码构建，用户态逐步切换到本 ISO 的 `trimfs.tgz`，并完成真实全量刷入验收。上文“不是原生镜像 donor”描述的是原有默认流程和分发边界，不构成禁止用户授权的本地实验输入。现在已独立记录内层归档摘要；用户态及固件只用于本地私有实验，不导入 Git、不分发。完整镜像构建和 DTBO 预检前不要求用户接入或等待设备；RAM 启动不代替刷入验收。该目标仍不等同于宣布整个 ISO 用户态、OTA 或正式发布已兼容。
