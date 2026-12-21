# 2026-12-21 原生镜像无线与启动验收

全量刷入 `165c9bb` 构建的 DTBO、Boot 与 RootFS 后，真机运行 `7.3.10-csot-sm8250`。控制器启用，固定地址回读符合设备树；用户核对配对码后，手机返回 `Paired: yes`、`Bonded: yes`。配对后未保持连接，音频与文件传输未验。

企业 Wi-Fi 首次连接失败，日志显示证书尚未生效。设备 RTC 读数接近 1970 年，系统时间为 2025 年。通过 SSH 校准系统时间后，用户连接 Wi-Fi，网卡获得 IPv4，随后 NTP 显示已同步。此结果覆盖手动校时后的连接。

BQ25970 启动日志记录历史 watchdog 标志已清除，健康状态为 `Unknown`，当前未充电。USB SDP 下电池处于放电状态，PPS 高压充电待墙充复验。BlueZ 服务运行，未见此前 SAP 初始化告警。系统无失败单元，首次启动仍有 TRIMEVENT 的 BLE 初始化失败和显示超时日志，原因待查。

镜像 SHA256 为 Boot `c4e028039da7895cd29a54e4a381b3a80b9b455b696e380d14a1791ba4238527`、RootFS sparse `6f70d7210469d8bcbcf890b0a619f3596a45e68e7e10498bf0a97ed5e107dee7`、DTBO `70840bc4ecc8b76158d746610ccbe812ee425fa27d5abf1b13d623a7949461f6`。原始日志保留在本地。

```umi-evidence
level: L3
claim: 指定手机完成配对绑定，校时后企业 Wi-Fi 已连接
result: PASS
date: 2026-12-21
environment: 小米 10 真机，原生 fnOS 7.3.10 CSOT
origin: local
repository: Ben8368/sm8250-umi
branch: codex/fnos-native-cache
source_sha: 165c9bbb55bf6cac86fdb3279b828f2d3131adf4
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
profile: csot
toolchain: GCC 13.3.0, LLD 19.1.1
config: kernel .config SHA256 2403dfa238e30789060a124ce6315e6d443f1ffcd9fb5c46a78813da925183cb
device: Xiaomi Umi
variant: CSOT 90 Hz
authorization: 用户授权全量刷写并确认蓝牙配对码
artifact_sha256: c4e028039da7895cd29a54e4a381b3a80b9b455b696e380d14a1791ba4238527
commands: bluetoothctl info，nmcli device status，timedatectl，journalctl
exit: 0
scope: 已刷入配套 RootFS 的配对绑定与校时后的 Wi-Fi 连接
not_covered: 蓝牙业务传输，PPS 高压充电，自动离线校时脚本的真机端到端执行
```
