# Umi OTA 可靠性验证

日期为 2026-12-28。测试固件启用了槽内启动参数和 300 秒看门狗首次打开窗口。测试镜像只包含 c1193 稳定槽，首启时登记试启动服务。

## 构建与主机验证

| 工件 | SHA-256 |
| --- | --- |
| `boot.img` | `e1a881269149bb38d8ed5146c5d3b64c155a6b5db9cc645e155ef4b7c74456c7` |
| `dtbo.img` | `ddeb27e95d213d4739178447b8bc33668add42988cef554de9f2b5da8dbddefd` |
| `rootfs.img` | `b4cb70383cdbc7781a11f713d34cd5caf83dc223a837d2de9b11462ce71abee8` |
| `rootfs.simg` | `d9ccc43a0872f58bdae0c1045342c81977ec2f98a188a57559d945804d56023b` |
| c1193 离线转换报告 | `d9bba5b883c7bc4ad2d73a46a696fea01b368ea481cd5382d9e2383d8a58c729` |

锁定的 fnOS 1.2.1011 ARM64 UEFI `trimfs.tgz` 摘要为 `a4b69d44356f024bb60bbc951f65ba7999f81bf329ee1c0c25ed6626dfdc8390`。BSP 的 30 个输入文件与 Linux `3318f10fa28986dc5767444de585e00369c4ace3` 的项目锁一致。原生镜像打包所用固件归档摘要为 `ca4e075569bca5813022c8114190b261ad6ef1a2bddd1ed962474bc807e06590`。

生成的 Btrfs 镜像通过 `btrfs check --readonly`。Android sparse 镜像含 162 个 RAW chunk、无 DONT_CARE chunk。初始槽 ID 为 `7b14de99eeede00fb65e32e2d9e2abc87bf84af77c88552087bf8a96cc6074a1`。独立的候选转换在私有副本上完成，重编 BSP 和生成试启动 initramfs 后得到槽 ID `99284814219fe5dbc289cda2c0a9f91d4130b1cad4a2d7c80d018a794711313e`，未改动原始树或发布候选。

Linux 仓库检查通过，U-Boot sandbox 的 16 项槽测试通过。远端 [UMI CI](https://github.com/Ben8368/sm8250-umi/actions/runs/52216224833) 的七项检查均通过，RootFS 作业执行 190 项测试。上述检查不替代设备启动或 OTA 实测。

[独立内核构建](https://github.com/Ben8368/sm8250-umi/actions/runs/52213751864) 在 `dd20ee0af609adc8f8d2f8f276d23bde8a3498a4` 通过，也通过了对打包后 NAS 模块的检查。后续 OTA 和工作流改动未改动该内核输入。

```umi-evidence
level: L2
claim: 构建 c1193 独立稳定槽的 Umi 全清镜像，验证 Btrfs 与 U-Boot 产物，并完成 c1193 离线候选转换
result: PASS
date: 2026-12-28
environment: WSL Ubuntu 24.04 与 Windows Fastboot 主机
origin: local
repository: Ben8368/sm8250-umi
branch: codex/wp13-ota-reliability
source_sha: 395c66a3b510fab81cfdc2693e0ec82c3cec5bb2
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: Umi CSOT U-Boot efi-trial 与 fnOS 1.2.1011 官方 c1193
toolchain: aarch64-linux-gnu-gcc 13.3.0、GNU binutils 2.42、Python 3.12
config: U-Boot umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
artifact_sha256: d9ccc43a0872f58bdae0c1045342c81977ec2f98a188a57559d945804d56023b
commands: U-Boot build.sh efi-trial、build-umi-official.py、native-rootfs.py prepare、install-umi-uboot-trial-rootfs.py、btrfs check --readonly、make-sparse-image.sh 的 RAW 转换、umi_ota_preflight.py
exit: 0
scope: Boot 构建与摘要校验、c1193 单槽 Btrfs 镜像装配、RAW sparse 块计数核对及同版离线转换
not_covered: 虚拟机外的启动、官方 OTA、试启动、看门狗复位，以及用户态和数据卷恢复
```

## 刷写前 c1275 探测

同一台 Umi 原运行 fnOS 1.2.1202 和 `6.18.18.c1275-trim`。新健康探测识别了运行中的 fnOS Nginx 监听器，确认登录页和实际读写挂载的 `/vol1` 均可访问。该探测没有启动或提升任何候选槽。

外接 USB 电源时，电池读数从 37% 上升到 41%，驱动在这段时间报告正在充电。设备当时的复充阈值为 71%，停充阈值为 80%。本次没有跨越阈值，无法判定此前 88% 的 UPS 事件成因。

使用本机 FFmpeg 的 H.264 V4L2 M2M 解码器处理短测试片时，Iris 固件报告异常，进程没有正常完成。视频硬解仍未通过。没有更改充电阈值、屏蔽 UPS 告警或替换视频固件。

## 全清镜像首启和 OTA 前基线

Fastboot 依次清除 `primary`、`userdata`，写入 `dtbo`、`boot` 和全部 15 个 `userdata` 分片，并成功发出 reboot。`fetch:super` 警告没有阻止实际写入。串口随后报告运行 `6.18.18.c1193-trim`、Btrfs 根卷和已激活的 USB 网络。WebUI 显示 fnOS 1.2.1011，完成管理员初始化和 Basic Btrfs 建卷。首启登记的服务结果为 `success`，`/dev/umi-trial-request` 已注册，命令行含 `umi.bootargs=1`，初始 `current` 是 c1193，dpkg 审计无输出。

首启现场发现 fnOS 会重建 Nginx include 目录。直接向厂商静态根目录写文件也触发其文件监控并重启 Nginx。试验性静态文件改动已撤回。后续状态页改为独立的 USB 只读服务，无需修改厂商目录。

连接测试 Wi-Fi 后，原厂更新页对这台设备提供 fnOS 1.2.1202 和 `6.18.18.c1275-trim`，另有两项独立的安全和稳定性更新。它们尚未被验证为第二个内核候选。确认官方自动重启前记录了下列完整分区和数据文件摘要。

| OTA 前读取对象 | SHA-256 |
| --- | --- |
| 完整 Boot 分区 | `0354af00c93a9098c7c18a8de55b59233aa82fe100b4e4498b6aeb044afd532b` |
| 完整 DTBO 分区 | `ddeb27e95d213d4739178447b8bc33668add42988cef554de9f2b5da8dbddefd` |
| 测试卷文件 | `32979b974717afc4f473c36bb04b1f070d73592df8e82daf027236c3f930ee9c` |
| c1193 `current.bin` | `9454a42ec241040680e61d8cf96553373cfe61d0257e3bfa1a475e857e3833b3` |

```umi-evidence
level: L3
claim: 全清镜像启动 c1193，成功完成试启动登记、fnOS 管理员初始化和 Basic Btrfs 建卷
result: PASS
date: 2026-12-28
environment: Windows Fastboot 与 USB 管理网络，fnOS 1.2.1011
origin: local
repository: Ben8368/sm8250-umi
branch: codex/wp13-ota-reliability
source_sha: 395c66a3b510fab81cfdc2693e0ec82c3cec5bb2
linux_sha: NOT APPLICABLE: 官方 c1193 二进制未提供 Linux 源码提交；BSP 用锁定的 3318f10fa28986dc5767444de585e00369c4ace3
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: Umi CSOT U-Boot efi-trial 与官方 c1193 fnOS 1.2.1011
toolchain: aarch64-linux-gnu-gcc 13.3.0、GNU binutils 2.42；机上登记使用 Debian GCC 12.2.0
config: U-Boot umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 2026-12-28 用户明确授权清除 primary 和 userdata 并刷写真机
artifact_sha256: d9ccc43a0872f58bdae0c1045342c81977ec2f98a188a57559d945804d56023b
commands: Fastboot 清除、写入并重启；USB ACM 取证；fnOS 网页首设及建卷；SSH 核对服务、运行内核、槽位、卷读写、dpkg 和分区摘要
exit: 0
scope: 全清刷写与首启、USB 管理、稳定槽及登记、单个非空测试卷的升级前状态
not_covered: 升级后状态、重复 OTA、掉电与看门狗恢复、正式发布
```

## 官方 OTA 与人工重试

北京时间 11:57 从网页确认升级后，原厂更新器执行 `preupdate`，依次安装 1.2.1202 和 c1275 相关包，执行 `postupdate` 后自动重启。实际 image postinst 自动入队。停机阶段在 12:15:42 至 12:16:16 构建并写入一次性请求，报告中保留 `/vol1`（Btrfs）健康检查。此阶段没有人工补头文件、暂存、重排队或重启。

**这次无人干预的内核升级未通过。** 自动重启后 12:16:48 的第一份持久 journal 属于 c1193，`current.bin` 保持不变，试启动清单转为 `rolled-back.bin`（`27c7d316899709800f8a4340ac5e139d9a0f3f9e51552bbeb47eaf7673a4cf5f`）。没有候选 journal、pstore 或可用的 U-Boot 早期串口记录，无法确定是载入、校验、EFI 交接还是早期 Linux 失败。fnOS 已为 1.2.1202，WebUI 和数据卷可用，dpkg 审计无输出。升级前后的 Boot、DTBO 和卷文件摘要一致。

随后在同一系统上人工将已安装的 c1275 重新入队并调用正常重启，未重装官方包。12:21:16 的持久 journal 与串口均记录 c1275，健康确认在 12:21:39 已完成。`current.bin` 和 `confirmed.bin` 均为 `8b89eeea9a06fc786a584a3e1ac87774784c32f538de8eb41b0e30d1e0758607`，`previous.bin` 匹配表中的 c1193 清单。`qcom_wdt` 状态为 `inactive`，Boot、DTBO 与测试卷摘要仍与表中一致。两次候选的 Image 和 DTB 相同，initramfs 内容差异限于 13 个 BSP 模块；去除比较副本的调试信息和 build ID 后，13 对模块均逐字节一致。这不足以确定首次回退原因。

在同台设备分两个不同临时目录重编 c1275 BSP。修正 Kbuild 的调试路径后，13 个完整模块文件的 SHA-256 均匹配。此项只验证同一设备、工具链与内核包上的重编可复现性。新状态页经 USB 管理接口返回 HTTP 200，分别显示真实回退和重试后的确认状态。联网后官方系统更新页报告 1.2.1202 已是最新版本，单列的安全及稳定性更新未作为第二次内核 OTA 执行。

```umi-evidence
level: L3
claim: 官方网页 OTA 自动安装 fnOS 1.2.1202 并自动构建候选，首次内核切换失败，人工重排队后 c1275 启动与确认通过
result: FAIL
date: 2026-12-28
environment: 小米 10 Umi CSOT、U-Boot efi-trial、fnOS 1.2.1011 至 1.2.1202 官方更新
origin: local
repository: Ben8368/sm8250-umi
branch: codex/wp13-ota-reliability
source_sha: 395c66a3b510fab81cfdc2693e0ec82c3cec5bb2
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: 全清镜像上的 c1193 稳定槽和官方 c1275 候选
toolchain: 设备 GCC 12.2.0-14+deb12u1、Python 3.11、GNU Make 4.3
config: U-Boot umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 2026-12-28 用户真机刷写和 OTA 验收授权
artifact_sha256: 27c7d316899709800f8a4340ac5e139d9a0f3f9e51552bbeb47eaf7673a4cf5f
commands: 官方网页系统更新；SSH 核对 journal、运行内核、dpkg、槽位和完整分区摘要；人工重新入队及暖重启
exit: NOT APPLICABLE: 网页更新无独立退出码；自动重启后运行的是旧内核，由 uname 与回退清单判定
scope: 一次官方自动更新、安装钩子、候选暂存、自动回退到 c1193、人工重试确认 c1275、保留数据和原 Boot/DTBO
not_covered: 首次回退根因、无人干预的成功切换、第二组官方内核、掉电恢复和看门狗复位因果
```

## 故障候选回退复测

以已确认的 c1275 Image 和 DTB 构造独立试启动槽，initramfs 的静态 `/init` 只循环执行 `pause()`。启动前写入并回读一次性请求。暖重启后，设备回到正常 c1275 `current`，旧 c1193 `previous` 仍在，两份清单与试验前完全一致；故障清单转入 `rolled-back.bin`，Boot、DTBO、测试文件摘要保持不变，状态页显示回退。上次 journal 结束和本次启动相隔约 31 秒。没有采到候选执行标记或早期复位原因，不能据此证明故障候选已进入 `/init` 或复位由看门狗触发。

## 独立硬件看门狗试验

另在已确认的 c1275 稳定系统中单独测试 `qcom_wdt`，当时没有排定或待确认的槽位。同步文件系统后打开 `/dev/watchdog0`，读回 `active` 和 12 秒超时，在最后一次喂狗后故意等待，不发出软件重启命令。北京时间 12:32:19 为最后一次喂狗，旧内核 journal 在 12:32:30 留下 `watchdog0: pretimeout event`，随后管理连接中断。电脑在 12:34:50 重新枚举 USB ACM，读回新 Boot ID、稳定 c1275、健康服务和 `inactive` 的看门狗。Boot、DTBO、两个槽清单和测试文件摘要均未变，未重刷分区。设备 RTC 在复位后时间有跳变，不能用两个 journal 的墙钟差计算恢复时间。此试验证实了预超时事件及之后的稳定槽恢复，复位原因寄存器未提供有效值，不能据此归因前两次候选回退。
