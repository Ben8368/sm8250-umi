日期：2026-12-09
范围：Umi CSOT 上项目内核与 fnOS 1.2.1011 UEFI ISO 用户态的两次全量刷写；第二次启动进入用户态，但首启服务验收失败。

# fnOS UEFI ISO 用户态全量刷写与串口验收

2026-12-09 在 Umi CSOT 真机上先后全量刷入项目源码内核与 fnOS 1.2.1011 ARM64 UEFI ISO 的 `trimfs.tgz` 用户态。第一次因 `/proc` 和 `/sys` 挂载点缺失而冻结。修正镜像并再次完整刷入后，设备挂载根文件系统、进入 `multi-user.target`，USB NCM/ACM 和 WebUI HTTP 入口可用；但 SSH、TLS 依赖服务及 Docker 等首启服务有明确失败，整体验收仍为 FAIL。两次尝试分开记录，原始 Fastboot 与串口日志只保存在本地忽略目录。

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

## 存储空间挂载并手动启用 Docker 后的 UI 观察

2026-12-09 在 fnOS Docker 概览页，界面显示 Docker 服务开关已开启、存储位置为「存储空间 1 Basic」、开机自动开启已勾选；状态为「空闲」，没有项目、镜像或容器。fnOS「日志」应用切到错误等级后显示 0 项。该结果说明当前 UI 没有展示 Docker 事件错误，但不能证明 `dockerd` 健康或 API 可用。浏览器控制台仍有压缩前端输出的通用 `Object` 错误，无法归因到 Docker。

主机再次连接设备 TCP 22 仍收到拒绝，故没有尝试 SSH 登录，未能运行 `systemctl`、`journalctl`、`docker info` 或 `docker ps`。因此上文启动期 Docker 失败属于历史日志；存储挂载并手动启用后的 daemon 状态仍为 UNKNOWN。此观察没有操作 Docker 开关、容器、镜像或存储配置。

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
not_covered: dockerd 进程与 systemd 状态、Docker API、journal、容器运行、镜像拉取、重启恢复；未通过 SSH 执行 Docker CLI
```
