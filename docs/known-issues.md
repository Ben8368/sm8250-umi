# Umi 原生镜像已知问题

本文件记录真机确认的问题、源码修复状态及真机复验边界。旧镜像的失败记录保留；源码修复只在对应新镜像完成全量刷写并按明确范围复验后，计入该范围的真机结果，不外推到未测试功能。原始设备日志留在本地，不随本文件提交。

## 2026-12-24 fnOS RAM 启动等待网络超时

首次调查的重试日志中，NetworkManager 审计将 `umi-usb-setup` 的 `ipv4.method`
更新和重新激活归到 fnOS `network_service` 的同一 PID，底层 `umiusb0` 紧接着开始
DHCP。[首次调查重试记录](xiaomi-umi/evidence/uefi-survey-v2-20261224-retry.md)

QRTR 复测中，OVS 内部接口 `umiusb0-ovs` 已取得管理地址，SSH 和 HTTP 均可访问。
底层连接仍启用自动 IPv4 和无限重试，每 45 秒因未取得 DHCP 地址退出后重新激活，
符合 `NetworkManager-wait-online` 持续等待启动完成的条件。
[真机复测](xiaomi-umi/evidence/uefi-survey-v2-20261224-qrtr.md) · [NetworkManager 等待条件](https://networkmanager.dev/docs/api/latest/NetworkManager-wait-online.service.html)

当前 USB 脚本仅在项目静态配置仍适用时主动激活它。此改动有主机回归覆盖，
设备上仍需复验。后续修正底层 DHCP 重试时，需覆盖 OVS 开、关及 USB 重插时的连接归属。

## 2026-12-22 WebDAV 首次开启报错与无监听

Umi CSOT 上，关闭后首次开启时，WebUI 开关回到关闭，后台仍在 15 秒后启动
`webdav.service`。journal 显示这段时间 `share_service` 报 `Not found service`，
随后 systemd 才报告启动完成。固定的 `ExecStartPre` 等待与界面请求超时的现象一致。
原生镜像生成的配置还将 HTTP、HTTPS 均设为 false，且 `share_service` 在启停时可
重新写回这两个值，导致进程启动后没有监听端口。

源码现通过开机并行启动的 `umi-webdav-rpc-ready.service` 保留 TrimRPC 注册缓冲。
WebDAV 依赖该服务，注册完成后再次开启无需重复等待。显式重启 RPC 服务会刷新
readiness，提供方意外退出会使其失效。新镜像默认启用 HTTPS 5006，HTTP 5005 保持关闭。启动前
若两个传输均关闭，辅助程序启用 HTTPS；已有任一传输开启时保留配置。

在已初始化的测试机安装等效持久 drop-in、readiness unit 和传输辅助程序。
WebUI 关闭后单击一次显示“开启成功”，HTTPS 5006 返回 401
认证挑战，TLS 证书验证通过。此复验覆盖运行时适配。新镜像冷启动、认证文件操作与
客户端证书信任仍待验证。[运行时复验记录](xiaomi-umi/evidence/vaapi-webdav-20261222.md#webdav-运行时复验)。

## 2026-12-15 WebDAV 配置文件缺失（源码修复待复验）

本次设备日志显示，WebUI 开启 WebDAV 时，`share_service` 的
`WriteGlobalConfig` 打开 `/usr/trim/etc/webdav.conf` 失败，系统返回文件不存在。
启动期间还观察到服务前置等待被停止。现有服务策略已移除 donor 自动启动链接，
由 `share_service` 管理启停。

原生镜像组装现会在配置缺失时创建默认配置，保持 HTTP 和 HTTPS 关闭，
并保留已有配置。镜像检查同时要求配置文件存在且可写。设备上已补建同一默认配置，
未改变服务启停状态。WebUI 开关、认证文件操作和新镜像冷启动仍待真机复验。

## 2026-12-10 USB boot-summary 的 blockdev 参数错误（2eb66a4 L3 运行时修复确认）

源码 `devices/xiaomi/umi/rootfs-overlay/usr/local/sbin/umi-usb-bootlog` 的 `dtbo_digest()` 原先执行 `blockdev --getsize64 -- "$part"`。Umi 真机的 util-linux `blockdev` 将独立的 `--` 解析成未知命令，journal 每约 10 秒记录 `blockdev: Unknown command: --`，`dtbo_sha256` 因此保持 `unavailable`。周期摘要仍输出，其余服务字段可读；本次启动摘要的内核 warning 分类为 USB、storage、display 均为 0。

`2eb66a4` 于 2026-12-10 完整刷入后，journal 未再出现 `blockdev: Unknown command: --`。设备上只读运行 `blockdev --getsize64 /dev/disk/by-partlabel/dtbo` 得到 33,554,432 字节，随后读回 DTBO SHA-256 与本次随包 `dtbo.img` 一致。故此参数错误已在该镜像的真机运行时确认修复；这项手工读回证据不等同于声称启动摘要字段本身已成功采到。期间另有 `/dev/sde: Can't open blockdev`，属于不同日志，不与已修复参数错误混为一谈。

## 2026-12-10 WebDAV TrimRPC 注册时序（2eb66a4 L3 失败；d64d056 L3 限定范围复验）

源码 `18a4575` 与后续 `2eb66a4` 全量刷写后都观察到 `webdav.service` 在 TrimRPC 只注册 2/3 个权限服务时 panic（`request:3, received:2`）；2eb 启动时 `umi-share-tls.service`、`smbftpd.service`、`share_service.service` 正常。journal 显示 panic 所需服务为 `com.trim.main`、`com.trim.usersrv`、`com.trim.sysinfo`。2eb 启动期失败后，系统稳定时手动启动 WebDAV 成功，确认与启动竞态相符。运行时 `/run/trim_app_cgi/trim`、`usersrv`、`sysinfo` 分别对应三个 RPC socket。

2eb 的 drop-in 已排序相关服务并等待四个 socket，但真机证明 socket 出现仍早于 TrimRPC 注册完成。`7d635d2` 增加 15 秒缓冲；后续 `d64d056` 又移除了 donor `multi-user.target.wants/webdav.service` 自动启动链接，让 fnOS `share_service` 管理启停。d64 候选已通过 L2、DTBO 预检并完成全量刷写：冷启动没有 WebDAV ExecStart、TrimRPC panic 或 restart；首次设置后服务 inactive/disabled，share_service 记录 D-Bus `StopUnit/DisableUnitFiles:-2`、`Not found service webdav.service` 与 `webdav: no process found`。后续用户在 WebUI 点击开启后报告错误；刷新页面显示开关为开，systemd 显示服务 enabled/active、`NRestarts=0`，5005/5006 监听，`systemctl --failed` 为 0。对应日志在 17:59:06/07 仍有 `Not found service`，systemd 于 17:59:07 开始、17:59:22 启动完成；弹窗具体内容未留存，原因未定。HTTP/HTTPS 未认证请求返回 Basic challenge，HTTPS 证书与设备 `ca.crt` 一致。HTTP 5005 未重定向到 HTTPS；明文 Basic 认证有凭据泄露风险，本次未发送凭据，不要在 5005 上认证。认证后的 PROPFIND/文件操作及 FTPS 仍未验证（R-002）；这次不将它们判为通过。详见[刷写证据](xiaomi-umi/evidence/fnos-uefi-iso-boot-20261209/README.md)。

## 2026-12-10 SSH 登录账户 home 缺失（d64d056 L3 已复验）

`2eb66a4` 上 `xiaoluo` 的 passwd home 字段为 `/home/xiaoluo`，该目录不存在；SSH 登录成功但提示无法切换工作目录。`/etc/pam.d/common-session` 没有 `pam_mkhomedir`，ARM64 模块存在。源码 `7d635d2` 将 `session required pam_mkhomedir.so skel=/etc/skel umask=0077` 插入 `pam_unix` 后、`pam_systemd` 前，并对 donor 文件和模块执行 fail-closed 检查。`d64d056` 全量刷写后，用户完成首次 NAS 配置并启用 SSH；首次 SSH 登录自动创建 `/home/xiaoluo`，mode 为 `0700`，修复在该镜像和账户上通过真机复验。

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

下方 WebDAV / FTP 记录保留 2026-11-27 的 TLS 路径原始观察；本次 `umi-share-tls.service` 真机成功。WebDAV TrimRPC 服务注册时序的源代码修复与真机复验边界见本文件顶部。主机测试见 `distributions/fnos/scripts/tests/test_share_tls.py`；当前状态与边界见[能力表](xiaomi-umi/capabilities.md)与 [R-002](RISK_REGISTER.md)。

## 历史：WebDAV / FTP 不可用：TLS 证书门禁（2026-11-27）

以下日志记录的是 2026-11-27 的原始 TLS 故障。2026-12-09 的重构包已成功准备设备本地 TLS 身份。后续 TrimRPC 注册时序问题见 [d64d056 全量刷写与限定复验](xiaomi-umi/evidence/fnos-uefi-iso-boot-20261209/README.md#2026-12-10-d64d056-全量刷写与-webdavssh-复验)。

- 发现日期：2026-11-27
- 镜像：source `bc01c8b`，Linux `6.18.65`，profile `csot-90`，RootFS UUID `233f7317-1679-43a1-89f8-da0f85f11aa6`
- 现象：在 fnOS WebUI 开启 WebDAV 和 FTP，两项均报错；对应的 systemd 服务实际被跳过。
- 影响：WebDAV、FTP 不可用；Samba `smbd` 正常。
- 这是用户态/原生镜像适配问题。`d64d056` 已完成 WebDAV 启动的限定范围 L3 复验，详见[启动结果](xiaomi-umi/evidence/fnos-uefi-iso-boot-20261209/README.md#2026-12-10-d64d056-全量刷写与-webdavssh-复验)。WebUI 点击错误原因仍待查，认证文件操作与 FTPS 尚未验证。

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
