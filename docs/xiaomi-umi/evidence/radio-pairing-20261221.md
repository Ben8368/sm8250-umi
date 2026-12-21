# 2026-12-21 蓝牙配对与启动检查

在已刷入的私有地址 Boot 上，通过 SSH 使用 `bluetoothctl` 扫描并与用户指定手机配对。用户核对两端数字后确认，命令返回 `Pairing successful`。随后 `bluetoothctl info` 返回 `Paired: yes`、`Bonded: yes`、`Connected: no`。连接后的音频、文件传输和重连尚未验证。设备地址及配对码未记录在仓库中。

本次启动同时观察到 Wi-Fi 已连接、基础充电正常、失败的 systemd 单元为零。BlueZ SAP 插件初始化权限告警和 BQ25970 watchdog 锁存告警仍见于该版本。后续修复尚需刷写复验，充电泵高压充电未验证。

```umi-evidence
level: L3
claim: 指定手机完成蓝牙配对并建立绑定
result: PASS
date: 2026-12-21
environment: 小米 10 真机，运行 7.3.10-csot-sm8250，SSH 与 bluetoothctl
origin: local
repository: Ben8368/sm8250-umi
branch: codex/fnos-native-cache
source_sha: 805d9fa9c2f24e59241f1674e88b3e86b99752fd
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
profile: csot
toolchain: GCC 13.3.0, LLD 19.1.1
config: kernel .config SHA256 2403dfa238e30789060a124ce6315e6d443f1ffcd9fb5c46a78813da925183cb
device: Xiaomi Umi
variant: CSOT 90 Hz
authorization: 用户在本次对话中授权真机配对并确认数字一致
artifact_sha256: dd055d63c4fa78404723e363881c185918b56590f4478ca8356fb0a389aa0bb1
commands: bluetoothctl pair（用户指定手机），bluetoothctl info（同一手机）
exit: NOT APPLICABLE: 交互命令以 Pairing successful 和绑定属性判定
scope: Boot 基于所列源码，额外写入设备专用蓝牙地址到 DTB；其余内核与命令行未改
not_covered: 本次告警修复的真机验证、蓝牙业务连接、PPS 高压充电
```
