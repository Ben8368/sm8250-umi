# Umi 原生镜像已知问题

本文件记录在真机上确认、尚未修复的原生镜像问题。记录只用于存档和排期，不代表已修复或已验收；原始 journal 留在本地，不随本文件提交。

## 2026-12-09 UEFI ISO 用户态首次启动

第三次刷写的完整结果见[刷写证据](xiaomi-umi/evidence/fnos-uefi-iso-boot-20261209/README.md)。源码提交 `1d9b458` 已包含首次 host key 生成、受控 TLS 身份及未配置存储时跳过 Docker 的适配，并已在 Umi 真机全量刷写。host keys 与 TLS helper 均通过启动检查；Docker daemon/API 可用。新发现的启动限流与 WebDAV RPC 时序问题，以及后续修复状态如下。

- SSH 首启时报 `no hostkeys available`，TCP 22 主动拒绝。提交 `1d9b458` 的 `umi-ssh-hostkeys.service` 已在真机生成密钥，SSH 登录成功。
- `umi-share-tls.service` 因 ISO 自带的 `/usr/trim/etc/ssl.key/ca.key` 权限过宽而退出的问题已解决：重构包的本地 TLS 身份准备服务成功。但 WebDAV 启动时 TrimRPC 只注册了 2/3 个请求服务，发生 `not all services ready, request:3, received:2` panic 并退出；当前仍未完成 WebDAV/FTPS 端到端验证。
- `dockermgr --prepare-docker-config` 作为 `ExecCondition` 可在数据根尚未选择时跳过 Docker。真机随后确认 `docker.service` active，`docker info` 成功，数据根 `/vol1/docker` 位于已挂载 Btrfs 上；同时 `docker.socket` 因开机自动激活过早、反复触发上述跳过而达到 `service-start-limit-hit`。Docker DNS 等待前置脚本也因 Umi USB 网络不下发 DNS，等待 60 秒后报错；该步骤被忽略，dockerd 随后仍启动。当前源码移除该 socket 开机启用链接和无效 DNS 前置等待，主机适配测试通过；新镜像构建与真机复验仍待完成。当前没有镜像/容器，本次未拉取或运行容器。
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
