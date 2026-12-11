日期：2026-12-09 至 2026-12-10
范围：Umi CSOT 上项目内核与 fnOS 1.2.1011 UEFI ISO 用户态的多次全量刷写。历史失败按当时输入保留；最新 `d64d056` 全量刷写后完成限定范围的启动、SSH home、WebDAV 服务与 TLS 检查。fnOS WebUI 激活、认证文件访问、FTPS、Docker 存储配置及整版服务仍未完整验收。

# fnOS UEFI ISO 用户态全量刷写与串口验收

2026-12-09 在 Umi CSOT 真机上全量刷入项目源码内核与 fnOS 1.2.1011 ARM64 UEFI ISO 的 `trimfs.tgz` 用户态。第一次因 `/proc` 和 `/sys` 挂载点缺失而冻结。第二次修正挂载点后进入用户态，但首启 SSH、TLS 和 Docker 检查失败。第三次使用源码提交 `1d9b4580d335bc22f70133d253d02c73bdefb82a` 重构的私有包：完整刷写和用户态启动成功；SSH 主机密钥自动生成并可登录；Docker daemon/API 可用，但 `docker.socket` 仍失败且启动时没有 DNS；WebDAV 因 TrimRPC 服务未就绪退出。完整首启服务验收仍为 FAIL。原始 Fastboot、ACM 与 SSH 收集的完整启动报告只保存在本地忽略目录。

最新实机基线见本文末尾的 2026-12-10 记录：源码 `d64d056` 包已全量刷写并启动。WebDAV donor 自动启动链接已移除，冷启动没有 TrimRPC panic；手动服务稳定、HTTP/HTTPS 认证挑战和 HTTPS 证书身份检查通过。后续 WebUI 点击开启时报告错误，刷新后开关显示为开，服务为 enabled/active 且 5005/5006 监听；弹窗内容与原因未确认。认证文件操作和 FTPS 仍未验证。

```umi-evidence
level: L3
claim: 项目 6.18.67 csot-90 内核与 fnOS 1.2.1011 UEFI ISO 用户态的全量刷写及首启
result: FAIL
date: 2026-12-09
environment: Windows 主机、Android platform-tools Fastboot、设备屏幕控制台
origin: local
repository: Ben8368/sm8250-umi
branch: codex/fnos-uefi-iso-userland-material
source_sha: 61576924a95dc1b801150770ca4cf7a96cc10942
linux_sha: 18432203ad73e7a43af5a25973d8c8f0746a8121
profile: csot-90
toolchain: GCC 13.3.0、binutils 2.42、Make 4.3、DTC 1.7.0、pahole 1.25
config: 项目 csot-90 配置；Btrfs 根 UUID 5ebe566f-7ff0-400e-9003-18d79c18b911；fnOS 1.2.1011 UEFI ISO trimfs.tgz
device: Xiaomi 10 (Umi)
variant: CSOT 面板
authorization: 本次对话中用户明确授权对该 Umi 全量写入 dtbo、userdata、boot
artifact_sha256: cc0b2a17f0062eddb60afb366b77f9ea07968bf8baf2a90bd184f4afbc578f7e
commands: 私有包 flash-local.ps1 执行 dtbo、userdata、boot 刷写并重启；设备屏幕拍照观察
exit: NOT APPLICABLE: a physical boot has no host process exit code; the console failure is the independent result
scope: Fastboot product=umi、unlocked=yes；三分区均成功写入；内核挂载 Btrfs 根分区后到达 systemd；屏幕显示 /proc 与 /sys 不存在，systemd 报 early API filesystems 挂载失败并冻结
not_covered: 修正版重刷、USB NCM/ACM、WebUI、存储向导、网络、服务、OTA
```

首次失败包的 SHA256SUMS 文件 SHA-256 为 `84dac30766842ef9358b128c724218c34a9d2968a263afb544392e17dd9738cd`。其中 `boot.img`、`dtbo.img`、`rootfs.simg` 的 SHA-256 分别为 `8a1f052a8cd23814c590302f8b7a11716c759db9a292690ba99af6d90ee2fb6d`、`47cd75d0f1564355ef85b24ba4b1d1ecfeac3e7a6b11be480685d46c4b9cf4b9`、`cc0b2a17f0062eddb60afb366b77f9ea07968bf8baf2a90bd184f4afbc578f7e`。设备序列号不记录。

屏幕关键信息：

```text
systemd[1]: Failed to mount proc at /proc: No such file or directory
systemd[1]: Failed to mount sysfs at /sys: No such file or directory
Failed to mount early API filesystems.
systemd[1]: Freezing execution.
```

对首次刷写的 raw 根文件系统进行离线只读检查，确认 `/proc` 和 `/sys` 确实缺失。仓库 RootFS 适配器已补上必要挂载点创建与成品检查，并增加拒绝符号链接/非目录的回归用例。修正版是在原 raw Btrfs 镜像副本上只添加两个空的 `root:root`、`0555` 目录，保留其余镜像内容；Btrfs 只读检查、Windows `verify-package.ps1` 和 8 个主机单元测试均已通过。修正版 `rootfs.simg` SHA-256 为 `b4dd88c16cba0730f8d6890b9ade7b47956935f82cfe4e3550738d4174df9849`，已用于第二次全量刷写。

## 第二次全量刷写与当前启动结果

Fastboot 再次确认唯一设备 `product=umi`、`unlocked=yes`，并核对 `dtbo`、`userdata`、`boot` 容量。`dtbo`、`userdata` 7 个 sparse 分片、`boot` 和 `reboot` 均返回 `OKAY`，刷写脚本退出码为 0。设备启动 Linux `6.18.67-csot90-sm8250`，从 `/dev/sda34` 挂载 Btrfs 根分区，并将文件系统从约 9.8 GB 扩到 64 GiB 分区边界；systemd 到达 `multi-user.target`。USB NCM 在主机侧为 `172.16.42.2/24`，设备日志报告 `172.16.42.1/24`；ACM 回放本次启动日志，`http://172.16.42.1:5666/` 返回 HTTP 200。HTTP 可达不等同于完成网页登录或向导。

串口确认的主要故障：

- `ssh.service` 连续重试并触发启动限流；每次都报 `sshd: no hostkeys available -- exiting`。主机对设备 TCP 22 连接得到主动拒绝，因此尚未进入账号认证，用户提供的 SSH 凭据未被尝试。
- `umi-share-tls.service` 因 `/usr/trim/etc/ssl.key/ca.key` 对其他用户可读而退出；其依赖 `smbftpd.service` 与 `webdav.service` 随之失败。日志只证明权限检查失败，不证明该 donor 私钥应直接放宽权限。
- `docker.service` 多次启动失败，`docker.socket` 达到启动限流；后续 `dsmgr` 日志仍报告无法连接 `/var/run/docker.sock`。Docker 失败的直接原因尚未从本次日志确定。
- `ai_manager`、`trim_sac`、`multiple-downloads` 和 `trim_tfa` 首轮启动时因 RPC 服务未就绪而 panic/退出；journal 随后记录了自动重启后的 `Started`，但没有 SSH 现场状态采集，最终健康状态 UNKNOWN。`dsmgr` 早期也因 RPC broker socket 不存在退出。
- `/boot/board.json` 缺失，LED/GPIO 条件单元被跳过且风扇脚本记录错误；实际风扇/热管理行为未验证。NIC 重命名配置也缺失，但对应服务记录为完成。
- Btrfs fsck helper 不存在，因此 initramfs 记录跳过 `/dev/sda34` 检查；随后根分区仍成功挂载。QPCIe 早期报 `pwrseq unavailable (-517)` 和 `Device not found`，之后 QCA6390 端点被枚举、`ath11k` 加载固件；Wi-Fi 连接未测。
- 内核还记录 `Kernel image misaligned at boot` 与 PSCI `failed to set PC mode: -3` 两条固件/交接警告；本次启动继续进入用户态，但其余影响未单独测试。UFS `vdd-hba-supply` 未配置的提示按项目验收策略不单独判为 UFS 失败。
- BlueZ 的 VCP/MCP/BAP 音频 profile 因未启用 D-Bus experimental feature 而初始化失败；UPS 配置为空，NUT 单元按条件跳过。这两类日志不表示蓝牙控制器或本次无 UPS 场景不可启动。
- 大量 exFAT 探测失败来自启动期对非 exFAT 分区的探测，不能据此判定分区损坏。

完整启动日志、拆分文件、Fastboot 日志与主机观察保存在本地忽略目录 `out/fnos-iso-private-1.2.1011/umi-flash-61576924a95dc1b801150770ca4cf7a96cc10942-retry1/`。Fastboot 日志 SHA-256 为 `98ca29a6f89580b11bb0dc2038879d4182941acbef270f2386a6ee1fc1bab8d9`；ACM 原始日志为 `0fd83ac2db0c4c45aa9f54adf748da7f4129156a1385cb206cff25df66df3ffe`，kernel/system/events 拆分文件分别为 `3aac7f9f8d3e68c12deb23ed0c00a0eaf2c47cca753f8318f77604df6e55ab4b`、`443a198e82e76a0a76d76948299bfa0e830acf5e9c7c309bc0514e478c0c947e`、`5c43ac78745f640eb574f09423cf93c9a8c88f77064a1eb7d4e06a8cf8044c89`。串口流未提供 Boot ID；设备日志的系统时间仍为 2025-11-29，主机采集时间为 2026-12-09，故以启动单调时间与串口采集事件定位。由于 SSH 未监听，仓库规定的 `collect-boot-evidence.sh` 完整报告（含只读 GPT）未采集。没有尝试在设备上生成 SSH 主机密钥、调整 donor TLS 私钥、配置 Docker 数据根、初始化卷或改写分区。

```umi-evidence
level: L3
claim: 修正挂载点后的 fnOS 1.2.1011 用户态全量刷写及首启服务验收
result: FAIL
date: 2026-12-09
environment: Windows 主机、Android platform-tools Fastboot、USB NCM/ACM、fnOS 首启用户态
origin: local
repository: Ben8368/sm8250-umi
branch: codex/fnos-uefi-iso-userland-material
source_sha: 61576924a95dc1b801150770ca4cf7a96cc10942
linux_sha: 18432203ad73e7a43af5a25973d8c8f0746a8121
profile: csot-90
toolchain: GCC 13.3.0、binutils 2.42、Make 4.3、DTC 1.7.0、pahole 1.25
config: fnOS 1.2.1011 UEFI ISO trimfs.tgz；Btrfs UUID 5ebe566f-7ff0-400e-9003-18d79c18b911；boot.img SHA-256 8a1f052a8cd23814c590302f8b7a11716c759db9a292690ba99af6d90ee2fb6d；dtbo.img SHA-256 47cd75d0f1564355ef85b24ba4b1d1ecfeac3e7a6b11be480685d46c4b9cf4b9；未提交 RootFS 策略文件 native-rootfs.py SHA-256 ed40532f155a20f0301787e48c48998088d208a3da406704b40fe6f074f7381，测试文件 SHA-256 29e67088e74445ca1a18d3176100703fb6c77ed1435f8117c17db69b7c42a6eb
device: Xiaomi 10 (Umi)
variant: CSOT 面板
authorization: 本次对话中用户明确授权对该 Umi 全量写入 dtbo、userdata、boot
artifact_sha256: b4dd88c16cba0730f8d6890b9ade7b47956935f82cfe4e3550738d4174df9849
commands: 私有包 flash-local.ps1 全量写入并重启；capture-usb-console.py --split-journal 采集 COM11；Windows 检查 USB NCM 地址、HTTP 入口和 TCP 22
exit: NOT APPLICABLE: 物理设备没有宿主进程退出码；刷写脚本退出码 0，但首启服务日志和 TCP 22 主动拒绝构成独立 FAIL 判据
scope: 三分区写入及重启成功；Btrfs 根挂载并扩至 64 GiB；systemd 到达 multi-user.target；NCM/ACM 可用且 WebUI HTTP 200；SSH 因无 hostkeys 失败，TLS helper 因 donor key 权限失败并阻断 WebDAV/FTPS，Docker 服务失败
not_covered: SSH 账号认证、完整 collect-boot-evidence 报告、网页登录与首次向导、Docker/数据卷配置、WebDAV/FTPS 端到端、Wi-Fi 关联、USB Host、OTA、长期稳定性
```

第一次刷写的失败证据和摘要仍保留在上文；设备序列号不记录。两次结果均不构成 ISO 全面兼容、OTA 支持或可发布结论。

设备原屏照片、Fastboot 写入日志、首次完整包和修正版完整包均保存在本地忽略目录 `out/fnos-iso-private-1.2.1011/`，不纳入 Git 或分发。

## 重刷前旧镜像的 Docker UI 观察（历史）

该观察发生在第三次全量重刷之前。在 fnOS Docker 概览页，界面显示 Docker 服务开关已开启、存储位置为「存储空间 1 Basic」、开机自动开启已勾选；状态为「空闲」，没有项目、镜像或容器。fnOS「日志」应用切到错误等级后显示 0 项。该结果只说明旧镜像 UI 没有展示 Docker 事件错误，不能作为当前重构包的状态证据。浏览器控制台仍有压缩前端输出的通用 `Object` 错误，无法归因到 Docker。

当时主机连接设备 TCP 22 收到拒绝，未能运行 `systemctl`、`journalctl`、`docker info` 或 `docker ps`。存储挂载并手动启用后的 daemon 状态在那次观察中为 UNKNOWN。此观察没有操作 Docker 开关、容器、镜像或存储配置。

```umi-evidence
level: L3
claim: 存储空间挂载并手动启用 Docker 后，fnOS UI 显示的服务开关、位置和事件错误筛选
result: PASS
date: 2026-12-09
environment: fnOS 1.2.1011 WebUI，经 USB NCM 在 Windows 浏览器观察
origin: local
repository: Ben8368/sm8250-umi
branch: codex/fnos-uefi-iso-userland-material
source_sha: 61576924a95dc1b801150770ca4cf7a96cc10942
linux_sha: 18432203ad73e7a43af5a25973d8c8f0746a8121
profile: csot-90
toolchain: GCC 13.3.0、binutils 2.42、Make 4.3、DTC 1.7.0、pahole 1.25
config: fnOS 1.2.1011 UEFI ISO trimfs.tgz 用户态；Btrfs 根 UUID 5ebe566f-7ff0-400e-9003-18d79c18b911
device: Xiaomi 10 (Umi)
variant: CSOT 面板
authorization: 本次对话中用户明确授权对该 Umi 全量写入 dtbo、userdata、boot
artifact_sha256: b4dd88c16cba0730f8d6890b9ade7b47956935f82cfe4e3550738d4174df9849
commands: 浏览器只读观察 Docker 概览和 fnOS 日志应用的错误等级筛选；Windows TCP 22 连通性探测
exit: NOT APPLICABLE: UI 状态观察没有独立进程退出码；错误筛选显示 0 项，SSH TCP 22 主动拒绝
scope: UI 报告 Docker 开关开启、存储空间 1 Basic、自动启动开启、无项目/镜像/容器；fnOS UI 错误事件筛选 0 项
not_covered: dockerd 进程与 systemd 状态、Docker API、journal、容器运行、镜像拉取、重启恢复；当时 SSH 不可达，未通过 SSH 执行 Docker CLI
```

## 第三次全量刷写：重构包当前验收

在上述历史观察后，使用私有包 `out/fnos-iso-private-1.2.1011/umi-flash-1d9b4580d335bc22f70133d253d02c73bdefb82a/` 完整写入 `dtbo`、`userdata` 和 `boot` 并重启。Fastboot 预检确认唯一设备 `product=umi`、`unlocked=yes`；三个分区写入和重启都返回 `OKAY`。随包 `dtbo.img`、`rootfs.simg`、`boot.img` SHA-256 分别为 `47cd75d0f1564355ef85b24ba4b1d1ecfeac3e7a6b11be480685d46c4b9`、`03a02fe9bcd43d7e598c923efb0378336b2eabeb264b7ac8bb012af677003858`、`8a1f052a8cd23814c590302f8b7a11716c759db9a292690ba99af6d90ee2fb6d`。运行时摘要报告活动 DTBO index 11，但 `dtbo_sha256=unavailable`；未将其当成读回校验。

ACM 摘要报告内核 `6.18.67-csot90-sm8250`、Btrfs 根文件系统、面板 ID `0B`，以及 `umi-usb-acm`、`umi-usb-network`、`trim_init`、`trim_nginx`、`usersrv` 为 active。主机 NCM 地址为 `172.16.42.2/24`，WebUI HTTP 入口返回 200。随后 SSH 可达，用户提供的账号验证成功。通过仓库 `tools/verify/collect-boot-evidence.sh 0` 收集的完整报告以 `COLLECTION END (status=0)` 结束，包含当前启动的完整 kernel/system journal、失败单元、只读 GPT、块设备和 Btrfs 信息。设备时钟落后于主机日期，日志按启动单调时间对照。完整报告和原始日志留在本地忽略目录，不随本次文档提交。

### Docker 现场

- `docker.service` 为 `active/running`、`Result=success`。`sudo docker info` 成功，Docker 28.2.2、`overlay2`、数据根目录 `/vol1/docker`；`docker ps -a` 和镜像列表均为空。
- `/vol1` 已挂载为读写 Btrfs（163 GiB，采样时已用约 6.1 MiB）。当前没有容器或镜像，因此本次未覆盖容器运行、镜像拉取或重启恢复。
- 当前失败单元只有 `docker.socket`，状态 `failed`、结果 `service-start-limit-hit`。早期多次启动遇到 `dockermgr` 的 `ExecCondition`，socket 随后触发限流。约 429 秒时 Docker 的 DNS 等待脚本 6 次未找到 nameserver 并退出 1；该 `ExecStartPre` 配置 `ignore_errors=yes`，所以 `dockerd` 随后仍成功启动。`docker info` 成功，说明采样时 daemon/API 可用；遗留问题是 socket 激活单元失败和启动期 DNS 检查，不是当前 Docker API 不可达。没有重启服务或清除失败状态。
- 当前查看的是 SSH/journal 与 Docker CLI/API，没有登录 WebUI 重查错误筛选；第三次重刷前 UI 的“错误 0 项”仅属于旧镜像。

### 同次启动的其他服务结果

`umi-ssh-hostkeys.service` 成功生成主机密钥，`ssh.service` 正常监听并接受登录，修正了前次的 SSH 无 hostkeys 故障。`umi-share-tls.service` 成功退出；但 `webdav.service` 在 TrimRPC 初始化时报告 `not all services ready, request:3, received:2` 并以状态 2 退出。`smbftpd.service` 为 active。故 Docker daemon/API 与 SSH 已通过窄范围现场检查，但完整服务验收仍为 FAIL。

当前私有证据文件：`fastboot-session.log` SHA-256 `5fb1057b5c9dc5a8079cc30fab6182ac0c2c82ec9a4db8efcc8889756b659ca0`；ACM 摘要 SHA-256 `122b79008861a6b489179d8b291e5529d994be3cd5d0fae8696daa1684583424`；SSH 完整启动报告 SHA-256 `df1c81ac3d09f9768d5db7d51225664bec99c1a5b82c8f775fcdfe57f62b18c5`。设备序列号、登录口令与原始报告不写入 Git。

```umi-evidence
level: L3
claim: Umi 上完整刷入源码提交 1d9b458 重构的 fnOS 1.2.1011 用户态镜像，并检查启动、SSH 与 Docker API
result: FAIL
date: 2026-12-09
environment: Windows 主机、Android platform-tools Fastboot、USB NCM/ACM、fnOS 首启用户态、SSH
origin: local
repository: Ben8368/sm8250-umi
branch: codex/fnos-uefi-iso-userland-material
source_sha: 1d9b4580d335bc22f70133d253d02c73bdefb82a
linux_sha: 18432203ad73e7a43af5a25973d8c8f0746a8121
profile: csot-90
toolchain: GCC 13.3.0、binutils 2.42、Make 4.3、DTC 1.7.0、pahole 1.25
config: fnOS 1.2.1011 UEFI ISO trimfs.tgz；Btrfs UUID 5ebe566f-7ff0-400e-9003-18d79c18b911；boot.img 8a1f052a8cd23814c590302f8b7a11716c759db9a292690ba99af6d90ee2fb6d；dtbo.img 47cd75d0f1564355ef85b24ba4b1d1ecfeac3e7a6b11be480685d46c4b9cf4b9；rootfs.simg 03a02fe9bcd43d7e598c923efb0378336b2eabeb264b7ac8bb012af677003858
device: Xiaomi 10 (Umi)
variant: CSOT 面板
authorization: 本次对话中用户明确授权对该 Umi 全量写入 dtbo、userdata、boot
artifact_sha256: 03a02fe9bcd43d7e598c923efb0378336b2eabeb264b7ac8bb012af677003858
commands: 私有包 flash-local.ps1 全量写入并重启；capture-usb-console.py 采集启动摘要；collect-boot-evidence.sh 0 收集完整只读启动证据；SSH systemctl、journalctl 与 Docker CLI/API 查询
exit: NOT APPLICABLE: Fastboot、启动与 SSH 验收由多条命令组成，没有单一总退出码；三分区写入与重启成功，但 docker.socket 限流且 WebDAV 在 TrimRPC 初始化时退出，整体结果为 FAIL
scope: 内核、Btrfs 用户态、NCM/ACM、WebUI HTTP 入口、SSH 登录和 Docker API；完整启动报告 status=0；Docker 0 镜像/容器，/vol1 Btrfs 已挂载
not_covered: WebUI 登录与事件筛选、容器运行/镜像拉取、Docker 重启恢复、WebDAV 端到端、Wi-Fi 关联、USB Host、OTA、长期稳定性
```

## 2026-12-10 第四次全量刷写与安全更新卡验收

使用源码提交 `18a45752420dffe82f6a30b4b5e8c7ea81f30180` 的私有包 `out/fnos-iso-private-1.2.1011/umi-flash-18a45752420dffe82f6a30b4b5e8c7ea81f30180/`，按 `dtbo → userdata → boot → reboot` 完成全量写入。Fastboot 预检为唯一 `product=umi`、`unlocked=yes`，分区容量通过；dtbo、userdata 七个 sparse 分片、boot 和 reboot 均返回 `OKAY`。该次不是 RAM 启动。包中 `boot.img`、`dtbo.img`、`rootfs.simg` 的 SHA-256 分别为 `8a1f052a8cd23814c590302f8b7a11716c759db9a292690ba99af6d90ee2fb6d`、`47cd75d0f1564355ef85b24ba4b1d1ecfeac3e7a6b11be480685d46c4b9cf4b9`、`af7e45e3b5e672b0231d55d80ed99b126aa942a04ca1d561c07147b71c80ec3b`。

本次运行内核为 `6.18.67-csot90-sm8250`，rootfs 为 Btrfs，DTBO 活动索引 11、面板 ID `0B`。NCM/WebUI 可达，SSH 登录成功。ACM 周期摘要持续报告 `umi-usb-acm`、`umi-usb-network`、`trim_init`、`trim_nginx`、`usersrv` 为 active，最近 120 条内核 warning 分类为 `usb=0 storage=0 display=0`；摘要的 `dtbo_sha256=unavailable` 不是分区读回验证。

### fnOS 安全与稳定性更新

在「更新和还原」中点击的是单独的「飞牛 fnOS 11月安全与稳定更新」卡片，不是上方 `fnOS 1.2.1202` 的整版「立即更新」。卡片随后显示禁用按钮「已安装」，并显示「自动更新已关闭，暂无可用更新」。安装后设备继续提供 WebUI/SSH；`/var/run/reboot-required` 不存在，未发生重启。基础 `trim` 包仍为 `1.2.1011`，运行项目内核仍为 `6.18.67-csot90-sm8250`；整版 `1.2.1202` 更新仍单独待处理，没有点击。故本项 L3 结果只覆盖该更新卡的安装状态与安装后系统可用性，不代表整版升级或安全补丁内容的独立验证。

该更新卡的安装状态验收：PASS。整版系统服务验收：FAIL，原因见下方 WebDAV 与 boot-summary 记录。

### Docker、UPS、防火墙和其他后台状态

- Docker 28.2.2 的 `docker.service` 为 `active/running`、`Result=success`、`NRestarts=0`；`docker info` 成功，数据根为 `/vol1/docker`，驱动 `overlay2`。没有容器或镜像。`docker.socket` 为 inactive，符合本次源码移除 eager socket activation 的策略；当前 `systemctl --failed` 为 0。早期的 `dockermgr --prepare-docker-config` 曾在配置未就绪时跳过，用户手动启用后检查成功，未留下失败单元。
- UPS 页面开关显示开启、剩余电量 99%、市电供电。设备 sysfs 中的 `qcom-battery` 报告 99% 且正在充电，USB 充电源在线；但 `/etc/nut/ups.conf` 没有 UPS 设备，`nut-server` 与 `nut-monitor` 按 `ExecCondition` 跳过。因此页面反映的是支持开关及设备自身电池/充电状态，不能证明外接 UPS 已接入；未验收 UPS 遥测或断电动作。
- 防火墙页面开关显示开启；高级设置为 Auto（优先 XDP native），并勾选“默认允许访问”。入站和出站当前展示的规则均为允许，未匹配规则也允许。`ip -j -d link show` 看到 XDP program ID 57 已挂到 `wlp1s0` 与 `umiusb0`，mode 字段为 2。虽然 `firewalld`/`iptables` unit 不存在、`nftables.service` inactive、iptables INPUT/OUTPUT 为 ACCEPT，但这些并不能否定 XDP 防火墙；上次据此判为“主机防火墙未启用”是错误的。设备没有 `bpftool`，本次未读取该程序指令或进行丢包测试，所以只确认 toggle 与 XDP attachment，不能确认实际拦截效果；当前规则策略是默认放行。
- `umi-share-tls.service`、`smbftpd.service` 与 `share_service.service` active，但 `webdav.service` 在启动时因 TrimRPC `request:3, received:2` panic 退出并变为 inactive。此启动故障仍在，完整服务验收为 FAIL。
- SSH 登录提示账户 home directory 不存在；登录仍成功。`umi-usb-bootlog` 周期重复 `blockdev: Unknown command: --`，源脚本在 `devices/xiaomi/umi/rootfs-overlay/usr/local/sbin/umi-usb-bootlog` 中将 `--` 作为 `blockdev` 的选项终止符；此调用失败导致 `dtbo_sha256=unavailable`，但其余摘要帧与用户态服务状态仍可读取。`trim` 还记录缺少 `/var/trim/templates/` 并跳过模板目录；未观察到其导致服务失败。

Fastboot 日志 SHA-256 为 `d52e5740dcc630c9280a59e7af31d483eb0f6f574419bf1323fae76375e3ce85`；ACM 原始日志 SHA-256 为 `857d453a00c92f034e98cf58adc86d2a720ec618363df47a24725c9710636ccb`。两份原始日志、镜像和更新后的私有摘要仅保存在本地忽略目录，未加入 Git。

```umi-evidence
level: L3
claim: 在源码 18a4575 的 Umi fnOS 真机上安装单独的 2026-11 安全与稳定性更新卡
result: PASS
date: 2026-12-10
environment: Xiaomi 10 Umi CSOT、fnOS WebUI，经 USB NCM
origin: local
repository: Ben8368/sm8250-umi
branch: codex/fnos-uefi-iso-userland-material
source_sha: 18a45752420dffe82f6a30b4b5e8c7ea81f30180
linux_sha: 18432203ad73e7a43af5a25973d8c8f0746a8121
profile: csot-90
toolchain: GCC 13.3.0、binutils 2.42、Make 4.3、DTC 1.7.0、pahole 1.25
config: 已全量刷入项目 6.18.67 内核与 fnOS 1.2.1011 UEFI ISO 用户态
device: Xiaomi 10 (Umi)
variant: CSOT 面板
authorization: 用户明确要求点击安装该更新卡并完成真机验收
artifact_sha256: af7e45e3b5e672b0231d55d80ed99b126aa942a04ca1d561c07147b71c80ec3b
commands: WebUI 点击指定的安全与稳定性更新卡并检查安装后页面、SSH、运行内核与 reboot-required 状态
exit: NOT APPLICABLE: UI 操作没有宿主进程退出码；页面状态明确转为“已安装”，且设备继续提供 WebUI/SSH、无 reboot-required
scope: 指定更新卡从待安装到已安装；fnOS 1.2.1011 继续运行
not_covered: fnOS 1.2.1202 整版更新、补丁内容/CVE 效果、重启后的新版内核行为
```

```umi-evidence
level: L3
claim: 源码 18a4575 全量刷入后安装 fnOS 单独的 2026-11 安全与稳定性更新卡，并检查设备启动、SSH、Docker、UPS 与防火墙后台状态
result: FAIL
date: 2026-12-10
environment: Windows 主机、Android platform-tools Fastboot、USB NCM/ACM、Xiaomi 10 Umi CSOT、fnOS 1.2.1011 用户态、SSH/WebUI
origin: local
repository: Ben8368/sm8250-umi
branch: codex/fnos-uefi-iso-userland-material
source_sha: 18a45752420dffe82f6a30b4b5e8c7ea81f30180
linux_sha: 18432203ad73e7a43af5a25973d8c8f0746a8121
profile: csot-90
toolchain: GCC 13.3.0、binutils 2.42、Make 4.3、DTC 1.7.0、pahole 1.25
config: fnOS 1.2.1011 UEFI ISO trimfs.tgz；Btrfs UUID 5ebe566f-7ff0-400e-9003-18d79c18b911；boot.img SHA-256 8a1f052a8cd23814c590302f8b7a11716c759db9a292690ba99af6d90ee2fb6d；dtbo.img SHA-256 47cd75d0f1564355ef85b24ba4b1d1ecfeac3e7a6b11be480685d46c4b9cf4b9；rootfs.simg SHA-256 af7e45e3b5e672b0231d55d80ed99b126aa942a04ca1d561c07147b71c80ec3b
device: Xiaomi 10 (Umi)
variant: CSOT 面板
authorization: 本次对话中用户明确授权 Umi 全量写入 dtbo、userdata、boot，并要求安装该安全与稳定性更新卡
artifact_sha256: af7e45e3b5e672b0231d55d80ed99b126aa942a04ca1d561c07147b71c80ec3b
commands: 私有包 flash-local.ps1 全量刷写并重启；ACM 摘要采集；WebUI 安装指定更新卡；SSH 查询 Docker CLI/API、systemd 状态、UPS/firewall/共享服务 journal 与包版本
exit: NOT APPLICABLE: Fastboot、WebUI 与 SSH 检查由多条命令组成，没有单一总退出码；分区写入与重启 OKAY，但 WebDAV 与 boot-summary 子项失败，整体结果为 FAIL
scope: 全量物理刷写；项目内核启动、Btrfs、NCM/WebUI、SSH、指定更新卡 UI 状态、Docker 服务/API、UPS NUT 条件跳过、防火墙服务与规则、共享服务状态
not_covered: fnOS 1.2.1202 整版升级、补丁 CVE/安全效果独立验证、UPS 设备通信和断电动作、主机防火墙流量规则、容器创建/镜像拉取、WebDAV 端到端、Wi-Fi、USB Host、OTA、长期稳定性
```

## 2026-12-10 `2eb66a4` 全量刷写与启动故障复核

私有包 `umi-flash-2eb66a42cb179b1567b8d7ab552dc60757fa9d9e` 按 `dtbo → userdata → boot → reboot` 完成全量写入；唯一 Fastboot 设备为 `product=umi`、`unlocked=yes`，分区容量及下载上限通过，`dtbo`、`userdata` 七个 sparse 分片、`boot` 与重启均返回成功，刷写脚本退出码为 0。设备启动项目内核 `6.18.67-csot90-sm8250`，挂载 Btrfs，NCM/ACM、WebUI 和 SSH 可用。

启动后 WebDAV 因 TrimRPC 权限服务仅注册 2/3 项而 panic（`request:3, received:2`）并处于 inactive。等服务稳定后手动 `systemctl start webdav.service` 成功；诊断结束后将其停止以还原采样前状态。SSH 登录成功，但显示无法切换到 `/home/xiaoluo`；passwd home 字段存在、目录缺失，PAM common-session 没有 `pam_mkhomedir`，对应 ARM64 模块存在。`systemctl --failed` 为 0，不覆盖 WebDAV journal 中的 panic。

USB 摘要日志未再出现 `blockdev: Unknown command: --`。只读执行 `blockdev --getsize64 /dev/disk/by-partlabel/dtbo` 得到 33,554,432 字节，设备上该分区读回 SHA-256 与本包 `dtbo.img` 一致；不以此冒充串口摘要字段已成功回读。Docker 因新刷后的首次配置尚未选择存储空间，`dockermgr --prepare-docker-config` 退出 1 并跳过 daemon；本次未创建存储或改动其配置。

本次是启动与服务复核，WebDAV/FTPS 协议端到端、SSH 首登 home 自动创建和已选存储后的 Docker 均未覆盖。WebDAV 的注册缓冲和 SSH PAM 修复已在后续源码 `7d635d2` 提交，须使用新完整包再次验收。

```umi-evidence
level: L3
claim: 在 Umi 上完整刷入源码 2eb66a4 的 fnOS 1.2.1011 用户态包并复核首启、USB 与服务故障
result: FAIL
date: 2026-12-10
environment: Windows 主机、Android platform-tools Fastboot、USB NCM/ACM、fnOS 1.2.1011 用户态、SSH
origin: local
repository: Ben8368/sm8250-umi
branch: codex/fnos-uefi-iso-userland-material
source_sha: 2eb66a42cb179b1567b8d7ab552dc60757fa9d9e
linux_sha: 18432203ad73e7a43af5a25973d8c8f0746a8121
profile: csot-90
toolchain: GCC 13.3.0、binutils 2.42、Make 4.3、DTC 1.7.0、pahole 1.25
config: fnOS ARM UEFI ISO 1.2.1011 trimfs.tgz；Btrfs UUID 5ebe566f-7ff0-400e-9003-18d79c18b911；boot.img SHA-256 8a1f052a8cd23814c590302f8b7a11716c759db9a292690ba99af6d90ee2fb6d；dtbo.img SHA-256 47cd75d0f1564355ef85b24ba4b1d1ecfeac3e7a6b11be480685d46c4b9cf4b9；rootfs.simg SHA-256 7b484c55264e5267502ce39ad8f941171607618b3a8c1cab881ddffc87b243af
device: Xiaomi 10 (Umi)
variant: CSOT 面板
authorization: 用户要求使用项目源码全量刷入验收，并授权覆盖该 Umi 的 dtbo、userdata、boot
artifact_sha256: 7b484c55264e5267502ce39ad8f941171607618b3a8c1cab881ddffc87b243af
commands: 私有包 flash-local.ps1 全量刷写并重启；SSH systemctl、journal 与只读块设备大小及摘要检查
exit: NOT APPLICABLE: 物理验收跨 Fastboot、启动及 SSH 多条命令；刷写脚本退出码 0，但 WebDAV TrimRPC panic 构成独立 FAIL 判据
scope: dtbo/userdata/boot 写入及重启；项目内核、Btrfs、NCM/ACM、WebUI、SSH 登录；USB blockdev 参数修复的运行时检查
not_covered: WebDAV/FTPS 协议端到端；SSH home 自动创建；配置存储后的 Docker daemon/API；启动摘要 DTBO 摘要字段本身；Wi-Fi、USB Host、OTA、长期稳定性
```

## 2026-12-10 `7d635d2` 新候选包 L2

源码提交 `7d635d2a26f06b22c7c1f266399deff7a6940524` 的私有候选包已基于锁定的 fnOS 1.2.1011 `trimfs.tgz` 与未改动的项目内核完整组装。RootFS Btrfs 只读检查无错误；boot/kernel/UUID 绑定通过；600 个模块与 `6.18.67-csot90-sm8250` vermagic 匹配。新增 WebDAV socket gate 后 15 秒注册缓冲与 PAM `pam_mkhomedir` 首登建 home 规则已在候选 RootFS 中回读确认。

原厂 Umi DTBO index 11 对从本包 `boot.img` 提取的精确 DTB 通过 `--protect-live` 预检。Windows 离线包校验匹配 `SHA256SUMS` 三项，确认 Android sparse header 有效且展开长度为 9,803,137,024 字节。`boot.img` SHA-256 为 `8a1f052a8cd23814c590302f8b7a11716c759db9a292690ba99af6d90ee2fb6d`；`dtbo.img` 为 `47cd75d0f1564355ef85b24ba4b1d1ecfeac3e7a6b11be480685d46c4b9cf4b9`；`rootfs.simg` 为 `ed2c2eb12ad7de3472743a5104ab8bae45748331e67fc7de8d97129109e15aed`，raw RootFS 为 `0031158ecf044b351edac68309c50c6237653a57942d5297aa78229268c0a698`。

构建时的主机侧 RootFS verifier 适配只移除 ISO 归档中本来就缺失的 Rockchip 模块请求；此适配不写入 fnOS 用户态。候选仍是私有实验包，本节只记录 L2 组装和预检；新包尚未 Fastboot 写入，WebDAV 启动竞态与 SSH 首登 home 修复仍待 L3 真机复验。

```umi-evidence
level: L2
claim: 为源码 7d635d2 组装 fnOS 1.2.1011 用户态全量刷写候选包并完成本地审计
result: PASS
date: 2026-12-10
environment: Windows 主机、Ubuntu WSL、Android sparse 工具、Umi 私有 ISO 提取物
origin: local
repository: Ben8368/sm8250-umi
branch: codex/fnos-uefi-iso-userland-material
source_sha: 7d635d2a26f06b22c7c1f266399deff7a6940524
linux_sha: 18432203ad73e7a43af5a25973d8c8f0746a8121
profile: csot-90
toolchain: GCC 13.3.0、binutils 2.42、Make 4.3、DTC 1.7.0、pahole 1.25
config: fnOS ARM UEFI ISO 1.2.1011 trimfs.tgz；Btrfs UUID 5ebe566f-7ff0-400e-9003-18d79c18b911；600 个模块通过；原厂 DTBO index 11 `--protect-live` 通过
device: Xiaomi 10 (Umi)
variant: CSOT 面板
authorization: 用户已授权后续在该 Umi 上执行 dtbo、userdata、boot 全量刷写验收；本 L2 阶段未连接 Fastboot 或写入设备
artifact_sha256: ed2c2eb12ad7de3472743a5104ab8bae45748331e67fc7de8d97129109e15aed
commands: RootFS Btrfs/readback 与模块审计；verify-release.sh；img2simg；DTBO `--protect-live` 检查；Windows verify-package.ps1
exit: 0
scope: 本地候选包哈希、RootFS、内核绑定、模块、DTBO 预检和 sparse 格式
not_covered: 新包 Fastboot 写入、重启、WebDAV/FTPS 协议端到端、SSH 首登 home 实际创建、外设和长期稳定性
```

## 2026-12-10 `d64d056` 全量刷写与 WebDAV/SSH 复验

私有候选包 `umi-flash-d64d05689e4de60531f83da0e9b24cd7cc2674e8` 在完成离线校验、RootFS/Btrfs 检查、600 个模块 vermagic 审计及原厂 DTBO index 11 对精确候选 DTB 的 `--protect-live` 预检后，按 `dtbo → userdata → boot → reboot` 写入授权的 Umi。唯一 Fastboot 设备报告 `product=umi`、`unlocked=yes`；dtbo、userdata 七个 sparse 分片、boot 和 reboot 均返回 `OKAY`，刷写脚本退出码为 0。

设备启动项目内核 `6.18.67-csot90-sm8250` 并挂载 Btrfs，NCM/ACM、WebUI 和 SSH 可用。ACM 连续两帧报告 DTBO index 11、panel `0B`，串口读到的 DTBO SHA-256 与候选 `dtbo.img` 一致；`trim_init`、`trim_nginx` 与 `usersrv` active，USB/storage/display kernel warning 计数均为 0。用户完成 NAS 首次设置并启用 SSH；首次登录自动创建 `/home/xiaoluo`，权限为 `0700`，确认 PAM home 修复生效。

重构移除了 donor 的 `multi-user.target.wants/webdav.service` 链接。首次设置后的设备状态为 `share_service.service` active、WebDAV inactive/disabled、端口 5005/5006 无监听，systemd 没有 failed unit；share_service journal 记录 D-Bus `StopUnit/DisableUnitFiles:-2`、`Not found service webdav.service` 与 `webdav: no process found`，但没有 WebDAV ExecStart、TrimRPC panic 或重启记录。因未操作 WebUI 开关，尚不能判断这些日志属于关闭态清理还是管理激活问题。临时手动启动 WebDAV 后，服务 active 超过 4 分钟、`NRestarts=0`，端口 5005/5006 均监听；HTTP 与 HTTPS 的 OPTIONS、PROPFIND 请求均返回 `401 Unauthorized` 和 Basic challenge。HTTP 5005 未重定向到 HTTPS；本次没有向明文端口发送凭据。HTTPS 使用 TLS 1.3，服务端证书 SHA-256 与设备 `/usr/trim/etc/ssl.crt/ca.crt` 一致，SAN 包含 `umi` 与 `172.16.42.1`。证书身份匹配不等于客户端已信任该私有叶证书。验证后停止 WebDAV，回到 inactive/disabled、无监听状态，`share_service` 仍 active，`systemctl --failed` 为 0。

Fastboot 原始日志 SHA-256：`e3e4fef12c21f760d98272dc95f7fb4dff79ba53d748510975c8f7130c55c9e7`；ACM 原始日志 SHA-256：`cfe2dd2affdb781ce0fa58bfbfdfd692d02925255646b90665463ff7a1dad371`；精选 SSH/HTTP 观察记录 SHA-256：`bf89ee7a4b5b9613c8769d0233ed8d282d7048b09b34a392f04f47e3ab36725f`。原始与精选记录、镜像、证书及其他私有物料均留在本地忽略目录，没有加入仓库。

本次结果只判定全量刷写与启动、SSH 首登 home、WebDAV 冷启动不再自动触发竞态、手动服务稳定性、未认证 HTTP/HTTPS challenge 及 HTTPS 证书身份检查通过。没有验证 fnOS WebUI 的 WebDAV 开关是否能启动服务、认证后的 PROPFIND/文件读写、FTPS、配置存储后的 Docker、OTA、外设及长期稳定性；这些未覆盖项不被视为功能通过。

```umi-evidence
level: L3
claim: 在 Umi 上全量刷入源码 d64d056 的 fnOS 1.2.1011 用户态包并复验启动、SSH home、WebDAV 冷启动与 TLS listener
result: PASS
date: 2026-12-10
environment: Windows 主机、Android platform-tools Fastboot、USB NCM/ACM、fnOS 1.2.1011、SSH、直接 NCM HTTP/HTTPS
origin: local
repository: Ben8368/sm8250-umi
branch: codex/fnos-uefi-iso-userland-material
source_sha: d64d05689e4de60531f83da0e9b24cd7cc2674e8
linux_sha: 18432203ad73e7a43af5a25973d8c8f0746a8121
profile: csot-90
toolchain: GCC 13.3.0、binutils 2.42、Make 4.3、DTC 1.7.0、pahole 1.25
config: fnOS ARM UEFI ISO 1.2.1011 trimfs.tgz SHA-256 a4b69d44356f024bb60bbc951f65ba7999f81bf329ee1c0c25ed6626dfdc8390；Btrfs UUID 5ebe566f-7ff0-400e-9003-18d79c18b911；boot.img SHA-256 8a1f052a8cd23814c590302f8b7a11716c759db9a292690ba99af6d90ee2fb6d；dtbo.img SHA-256 47cd75d0f1564355ef85b24ba4b1d1ecfeac3e7a6b11be480685d46c4b9cf4b9；rootfs.simg SHA-256 f9f0ab5a71825bdf5f507ebb1b1aa63553a867ba9194d781260a373b8c83ea3a
device: Xiaomi 10 (Umi)
variant: CSOT 面板
authorization: 用户明确授权该 Umi 的 dtbo、userdata、boot 全量写入并要求真机验收
artifact_sha256: f9f0ab5a71825bdf5f507ebb1b1aa63553a867ba9194d781260a373b8c83ea3a
commands: verify-package.ps1；flash-local.ps1；ACM 摘要采集；SSH id/stat/systemctl/journalctl/ss 检查；直接 USB NCM curl OPTIONS 与 PROPFIND；TLS 证书摘要比对
exit: NOT APPLICABLE: 多步真机验收没有单一总退出码；Fastboot 刷写脚本退出码为 0，所有分区和 reboot 返回 OKAY，独立启动/SSH/WebDAV/TLS 判据均符合本记录的限定范围
scope: 完整 dtbo/userdata/boot 刷写与启动；项目内核、Btrfs、NCM/ACM/WebUI；SSH home 首登创建；WebDAV 不再冷启动自动竞态，手动运行超过四分钟；HTTP/HTTPS Basic challenge 与 HTTPS 证书匹配
not_covered: fnOS WebUI 管理的 WebDAV 开关；认证 PROPFIND 与文件读写；客户端对私有 TLS 证书的信任；HTTP 5005 认证行为；FTPS；配置存储后的 Docker；OTA、外设和长期稳定性
```

## 2026-12-10 WebDAV WebUI 开启状态复验

用户报告 WebDAV 开关点击后提示错误。助手首次读取页面时开关为关；刷新并重新打开“文件共享协议 → WebDAV”后，页面开关显示为开。SSH 只读检查确认 `webdav.service` 为 `enabled/active/running`、`Result=success`、`NRestarts=0`；5005 与 5006 均监听，`systemctl --failed` 为 0。用户选择的开启状态保持启用，未由助手停止服务。

设备 journal 在 17:59:06、17:59:07 记录 `share_service: Not found service webdav.service`；systemd 于 17:59:07 开始启动，并于 17:59:22 报告启动完成。两端口的匿名 `PROPFIND Depth: 0` 均返回 `401 Unauthorized` 与 Basic challenge，curl 退出码为 0；本次没有发送认证凭据。点击时的弹窗文本未采集，当前证据只能确认服务最终启用且页面刷新后与后台状态一致，不能确认提示错误的准确原因。

本次范围为 fnOS WebUI 开启后的最终持久状态、systemd 运行状态和未认证 WebDAV listener 响应。明文 HTTP 5005 的认证传输安全、HTTPS 证书客户端信任、认证文件操作及 FTPS 仍未覆盖。精选现场记录 SHA-256：`db522b069d3001da1c2fcbc9c0c1412ed2012363d36f899dd5e20f1a7a47a556`，原始系统日志仍留在本地忽略目录。

```umi-evidence
level: L3
claim: 在 d64d056 Umi fnOS 镜像上复验 WebDAV WebUI 开启后的持久状态与服务运行
result: PASS
date: 2026-12-10
environment: Xiaomi 10 Umi CSOT、fnOS 1.2.1011 WebUI、SSH、USB NCM
origin: local
repository: Ben8368/sm8250-umi
branch: codex/fnos-uefi-iso-userland-material
source_sha: d64d05689e4de60531f83da0e9b24cd7cc2674e8
linux_sha: 18432203ad73e7a43af5a25973d8c8f0746a8121
profile: csot-90
toolchain: GCC 13.3.0、binutils 2.42、Make 4.3、DTC 1.7.0、pahole 1.25
config: fnOS ARM UEFI ISO 1.2.1011 trimfs.tgz SHA-256 a4b69d44356f024bb60bbc951f65ba7999f81bf329ee1c0c25ed6626dfdc8390；Btrfs UUID 5ebe566f-7ff0-400e-9003-18d79c18b911；boot.img SHA-256 8a1f052a8cd23814c590302f8b7a11716c759db9a292690ba99af6d90ee2fb6d；dtbo.img SHA-256 47cd75d0f1564355ef85b24ba4b1d1ecfeac3e7a6b11be480685d46c4b9cf4b9；rootfs.simg SHA-256 f9f0ab5a71825bdf5f507ebb1b1aa63553a867ba9194d781260a373b8c83ea3a
device: Xiaomi 10 (Umi)
variant: CSOT 面板
authorization: 用户本人通过 fnOS WebUI 操作 WebDAV 开关；助手只读检查设备状态
artifact_sha256: f9f0ab5a71825bdf5f507ebb1b1aa63553a867ba9194d781260a373b8c83ea3a
commands: WebUI 刷新后检查开关；SSH systemctl/journalctl/ss 检查；USB NCM curl 匿名 PROPFIND
exit: NOT APPLICABLE: WebUI 与多条 SSH 检查没有单一总退出码；systemd 显示 enabled/active、无重启，两个匿名 PROPFIND 请求返回 401 且 curl 退出码均为 0
scope: WebUI 开启状态刷新后显示为开；webdav.service enabled/active、5005/5006 监听、无 failed units；匿名 HTTP/HTTPS PROPFIND 返回 Basic challenge
not_covered: 点击时错误弹窗的确切文本和原因；认证 PROPFIND 与文件读写；HTTP 5005 明文认证安全；HTTPS 客户端证书信任；FTPS；Docker、OTA、外设和长期稳定性
```
