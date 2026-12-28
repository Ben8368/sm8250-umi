# Umi 试启动回退诊断真机验收

2026-12-28，在[全清镜像 OTA 复测](uboot-ota-reliability-20261228.md)留下的 fnOS 1.2.1202 环境中，仅更新 Boot。Fastboot 报告 `Writing 'boot' OKAY` 和 `Rebooting OKAY`。DTBO、userdata 和独立数据分区均未刷写。已确认的 c1275 启动后，WebUI 登录页和只读 OTA 状态页均返回 HTTP 200。没有候选请求时，内核命令行记录 `umi.bootdiag=request-missing`，状态页仍显示上一次确认结果。

## 受控故障与回退

使用独立试启动槽和相同的稳定 c1275 系统。两次试验均通过正常 Linux 暖重启发起，未更改 `current` 与 `previous`。第一项将候选 initramfs 的首字节改动后保持清单不变。第二项用有正确清单摘要的非 EFI 数据模拟 `bootefi` 立即返回。此夹具仅用于验收，常规发布工具拒绝它。

| 注入故障 | 稳定内核命令行中的诊断 | 候选槽 ID |
| --- | --- | --- |
| initramfs 摘要不匹配 | `payload-rejected` | `692459f1de286afaa7515a25bc3f0405663f03ff66f8e01d00f9950efb85546c` |
| 非 EFI Image | `efi-returned` | `6a0812b0e84997f93e6b5594bbabe8d6b0e39f05a3c3341d5c2b1e4978541dd4` |

第一次在同次固件启动中回退。第二次的候选标记经 U-Boot 复位后仍在，说明预留 RAM 页能在这条暖复位路径上保留诊断。两次诊断中的候选 ID 均匹配 `rolled-back.bin`，确认服务退出码均为 0，确认日志和状态 JSON 记录了相应诊断。只读状态页两次均显示已回退。

在新 Boot 启动与两次回退后，稳定槽和确认槽 SHA-256 均为 `8b89eeea9a06fc786a584a3e1ac87774784c32f538de8eb41b0e30d1e0758607`，上一槽为 `9454a42ec241040680e61d8cf96553373cfe61d0257e3bfa1a475e857e3833b3`。整个 Boot 分区读回摘要从刷入后保持 `992d4ba63b7545eee542ce333cd229f409ae8aa4ad786d41beacaeec09a2f8cb`。DTBO 分区读回摘要 `ddeb27e95d213d4739178447b8bc33668add42988cef554de9f2b5da8dbddefd` 及数据卷校验文件摘要 `32979b974717afc4f473c36bb04b1f070d73592df8e82daf027236c3f930ee9c` 刷写和试验前后一致。正常 c1275 启动和回退后均读到 `/vol1` 为读写挂载的 Btrfs。

```umi-evidence
level: L3
claim: 刷入诊断 Boot 后运行原稳定 c1275，真机验证同次启动的载荷拒绝和跨暖复位的 EFI 返回诊断
result: PASS
date: 2026-12-28
environment: Windows Fastboot、USB 管理网络、fnOS 1.2.1202
origin: local
repository: Ben8368/sm8250-umi
branch: codex/wp13-ota-reliability
source_sha: 76a6cf49f0ffe87282701b4f8311b1e76706cc64
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
linux_sha: NOT APPLICABLE: 官方 c1275 二进制未提供 Linux 源码提交；BSP 使用项目锁定的 3318f10fa28986dc5767444de585e00369c4ace3
profile: Umi CSOT U-Boot efi-trial 与现有官方 c1275 稳定系统
toolchain: WSL aarch64-linux-gnu-gcc 13.3.0、GNU binutils 2.42；设备 GCC 12.2.0-14+deb12u1
config: U-Boot umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 2026-12-28 用户明确授权真机验收
artifact_sha256: 0f18705be9fdce0794e9434fefef1e6e0bd5e51833c78fd04e108da318311b7f
commands: fastboot flash boot 与 fastboot reboot；SSH 部署诊断和构造候选，systemctl reboot；核对槽 ID、状态 JSON、确认服务、状态页和 SHA-256
exit: 0
scope: 仅刷 Boot 后的稳定启动和两类受控故障回退；其余分区与数据保留，验证单条暖复位路径上的诊断持久性
not_covered: 新版官方 OTA、首次历史回退归因、物理掉电、冷启动、看门狗复位归因及正式发布
```

## 交接已发起的候选回退

另用稳定 c1275 的 Image 和 DTB，加上独立的合成 initramfs。该 initramfs 的 `/init` 尝试写入内核日志标记，再无限等待。候选槽 ID 为 `b6d1213b7544d74e2608dbf29f0fc67c4ced81cb5b4fad9e23c81cb392ce5476`。发起一次正常暖重启后，设备可经 USB 重新访问，运行已确认的 c1275，保留稳定槽、上一槽及测试文件摘要。稳定内核读到与候选 ID 匹配的 `umi.bootdiag=handoff-started`，回退清单 SHA-256 为 `9990db04ec22ebcc07332e52ad70afd9f4c2b1a36e0fa9fb3692c2067af99a3c`，诊断进入状态 JSON 和确认日志。

此项验证了 EFI 交接发起标记经复位后的回传。候选没有留下可用的 journal 或 pstore 标记，稳定内核报告看门狗 `bootstatus=0`。不能据此确认 Linux 到达候选 `/init` 或确定复位来源。

## 完整 initramfs 上的挂起注入

在 c1275 的实际 initramfs 副本中加入 `init-bottom` 前的验收夹具。它在 Btrfs 根卷写入执行标记，打开 `/dev/watchdog0` 后不再喂狗，并为软件重启兜底预留独立标记。候选槽 ID 为 `dec4d6d62df4b62ab23f6e0696c5434045c0cf8e8c4816319f8e37dd4ffc2f69`，initramfs SHA-256 为 `39ae2c80f30a43e245db461915e34a8ef3a74e222cfc805a3e28829af529cc50`。

发起暖重启后，主机观测超过 6 分钟无 USB 管理连接。用户按电源键重启，之后恢复管理连接。回读候选写入的记录，`umi.trial` 匹配候选，Linux 在启动第 18.91 秒进入夹具，第 18.97 秒打开 `qcom_wdt` 并读到 `active`、30 秒超时及 1 秒预超时。第 63.094 秒内核报告 `watchdog0: pretimeout event`。未找到软件重启兜底标记，稳定内核的 `bootstatus=0`，未取得独立的硬件复位原因。该次试验确认候选 Linux 已进入 initramfs 和看门狗已产生预超时，**无人干预恢复未通过验收**。

恢复后，稳定 c1275 确认服务退出码为 0，命令行和状态 JSON 记录 `handoff-started`，回退清单 SHA-256 为 `c28608953e2cecd803dd89df96528ea59855a290494ed3aef89cd02722a9bc59`。稳定槽、上一槽、Boot、DTBO 及数据文件摘要均与前述记录一致。保留诊断证据并移除测试候选后，恢复原 OTA 确认状态，WebUI 返回 HTTP 200，`/vol1` 为读写挂载且 `dpkg --audit` 无输出。
