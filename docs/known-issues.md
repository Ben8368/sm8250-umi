# Umi 原生镜像已知问题

本文件记录在真机上确认、尚未修复的原生镜像问题。记录只用于存档和排期，不代表已修复或已验收；原始 journal 留在本地，不随本文件提交。

## 2026-12-10 USB boot-summary 的 blockdev 参数错误

源码 `devices/xiaomi/umi/rootfs-overlay/usr/local/sbin/umi-usb-bootlog` 的 `dtbo_digest()` 执行 `blockdev --getsize64 -- "$part"`。Umi 真机的 util-linux `blockdev` 将独立的 `--` 解析成未知命令，journal 每约 10 秒记录 `blockdev: Unknown command: --`，`dtbo_sha256` 因此保持 `unavailable`。周期摘要仍输出，其余服务字段可读；本次启动摘要的内核 warning 分类为 USB、storage、display 均为 0。该问题未阻止启动，但使 DTBO 运行时摘要不可用，当前未修复。

## 2026-12-10 WebDAV TrimRPC 注册时序仍失败

源码 `18a4575` 的第四次全量刷写后，`umi-share-tls.service`、`smbftpd.service`、`share_service.service` 为 active；`webdav.service` 在 TrimRPC 只注册 2/3 个权限服务时 panic（`request:3, received:2`），最终 inactive。此次现象与 2026-12-09 的 WebDAV 问题相同，仍未完成端到端验收。详见[最新刷写证据](xiaomi-umi/evidence/fnos-uefi-iso-boot-20261209/README.md)。

## 2026-12-10 NUT 与主机防火墙观察

UPS 页面开关为开，页面显示 99% 和市电；设备的 `qcom-battery` 实际报告 99% 且正在充电，USB 充电源在线。另一方面 `/etc/nut/ups.conf` 无设备配置，`nut-server`/`nut-monitor` inactive。故 UI 值与 Umi 自带电池状态相符，但不能证明外接 UPS 已连接或 NUT 断电关机功能可用。

防火墙页面开关为开，工作模式为 Auto（优先 XDP native），且“默认允许访问”勾选。页面当前入站/出站规则均为允许，未匹配时也允许。`ip -j -d link show` 报告 XDP program ID 57 已挂到 `wlp1s0` 与 `umiusb0`，mode 字段为 2；这纠正了此前仅看 `firewalld`/nftables/iptables 而判断“防火墙未启用”的结论。主机 `firewalld`/`iptables` unit 不存在、`nftables.service` inactive、iptables INPUT/OUTPUT 为 ACCEPT，并不能否定 XDP 程序。设备未安装 `bpftool`，本次无法检查程序指令/规则命中；也未做丢弃流量用例。因此可以确认开关与 XDP attachment 存在，但不能确认它实际阻断流量；当前页面策略是默认放行。

## 2026-12-09 UEFI ISO 用户态首次启动

第三次刷写的完整结果见[刷写证据](xiaomi-umi/evidence/fnos-uefi-iso-boot-20261209/README.md)。源码提交 `1d9b458` 已包含首次 host key 生成、受控 TLS 身份及未配置存储时跳过 Docker 的适配，并已在 Umi 真机全量刷写。host keys 与 TLS helper 均通过启动检查；Docker daemon/API 可用。新发现的启动限流与 WebDAV RPC 时序问题，以及后续修复状态如下。

- SSH 首启时报 `no hostkeys available`，TCP 22 主动拒绝。提交 `1d9b458` 的 `umi-ssh-hostkeys.service` 已在真机生成密钥，SSH 登录成功。
- `umi-share-tls.service` 因 ISO 自带的 `/usr/trim/etc/ssl.key/ca.key` 权限过宽而退出的问题已解决：重构包的本地 TLS 身份准备服务成功。但 WebDAV 启动时 TrimRPC 只注册了 2/3 个请求服务，发生 `not all services ready, request:3, received:2` panic 并退出；当前仍未完成 WebDAV/FTPS 端到端验证。
- `dockermgr --prepare-docker-config` 作为 `ExecCondition` 可在数据根尚未选择时跳过 Docker。首次实机记录中，`docker.socket` 因开机自动激活过早达到 `service-start-limit-hit`，DNS 等待前置脚本也因 Umi USB 网络不下发 DNS 而超时；dockerd 随后仍启动。源码 `18a4575` 移除该 socket 开机启用链接和无效 DNS 前置等待；2026-12-10 新包构建与真机复验结果见下方：Docker daemon/API 通过、socket 未失败、DNS 前置等待未出现。历史记录保留；当前包仍未验证容器创建、镜像拉取或重启恢复。
- `/boot/board.json` 缺失导致 LED/GPIO 单元跳过和风扇脚本报错；没有核实适用于 Umi 的正确板级配置，风扇/热管理仍 UNKNOWN。

## 2026-12-09 WebDAV / FTP 当前状态

下方 WebDAV / FTP 记录保留 2026-11-27 的 TLS 路径原始观察；本次 `umi-share-tls.service` 真机成功，但 WebDAV 新启动因 TrimRPC 服务注册时序失败。主机测试见 `distributions/fnos/scripts/tests/test_share_tls.py`；当前状态与边界见[能力表](xiaomi-umi/capabilities.md)与 [R-002](RISK_REGISTER.md)。

## 历史：WebDAV / FTP 不可用：TLS 证书门禁（2026-11-27）

以下日志记录的是 2026-11-27 的原始故障。2026-12-09 的重构包已成功准备设备本地 TLS 身份；当前 WebDAV 启动问题是 TrimRPC 服务注册时序，见本文件顶部。

- 发现日期：2026-11-27
- 镜像：source `bc01c8b`，Linux `6.18.65`，profile `csot-90`，RootFS UUID `233f7317-1679-43a1-89f8-da0f85f11aa6`
- 现象：在 fnOS WebUI 开启 WebDAV 和 FTP，两项均报错；对应的 systemd 服务实际被跳过。
- 影响：WebDAV、FTP 不可用；Samba `smbd` 正常。
- 状态：TLS 路径为历史问题，已在 2026-12-09 私有包真机验证 helper 成功；WebDAV/FTPS 端到端仍未通过。与同期内核改动（音频、PCIe）无关，属于用户态/原生镜像适配。

### journal 证据

- `webdav.service - WebDAV Service was skipped because of an unmet condition check (ConditionPathExists=/usr/trim/etc/ssl.crt/ca.crt).`
- `smbftpd.service - smbftpd was skipped because of an unmet condition check (ConditionPathExists=/usr/trim/etc/ssl.crt/ca.crt).`（开启 FTP 时再次出现）
- `share_service: webdav: no process found`
- `share_service: smbftpd: no process found`
- `systemctl: smbftpd.service is not active, cannot reload.`

### 镜像与单元证据

- 镜像中 `/usr/trim/etc/ssl.crt/` 目录不存在；`/usr/trim/etc/` 只有 `rsa_private_key.pem`、`rsa_public_key.pem`、`network_gateway_cert.conf` 等文件。
- `/etc/systemd/system/webdav.service` 的 `ExecStart=/usr/trim/bin/webdav`；`/etc/systemd/system/smbftpd.service` 的 `ExecStart=/usr/trim/bin/smbftpd -D`。
- 两个服务都有 `90-umi-compat.conf` drop-in，内容为：
  ```
  [Unit]
  ConditionPathExists=/usr/trim/etc/ssl.crt/ca.crt
  ```
- 二进制期望的路径：
  - `webdav`：`/usr/trim/etc/ssl.crt/ca.crt`、`/usr/trim/etc/ssl.key/ca.key`
  - `smbftpd`：`/usr/trim/etc/ssl.crt/server.crt`

### 根因

`distributions/fnos/scripts/native-rootfs.py` 中的 `TLS_CERT` 和 `NATIVE_SERVICE_POLICY` 为 `webdav.service`、`smbftpd.service` 生成上述条件；原生镜像没有提供 fnOS 的 TLS 证书/密钥目录，因此两个服务被 systemd 跳过。WebUI 的开启动作仍会尝试启动/重载服务，表现为报错。

### 当时的后续方向（已由本地 TLS 身份方案替代）

- 在原生镜像中补受控的 `ssl.crt` / `ssl.key` 目录，或
- 为 WebDAV / FTP 提供不依赖 `ca.crt` 的受控服务适配；两种方案都需要单独验收，不并入内核改动。
