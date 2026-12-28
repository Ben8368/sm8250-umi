# Umi 全新系统经 WebUI 自动切换官方内核

2026-12-28，在同一台 Xiaomi Mi 10 Umi CSOT 上重新构建并写入 fnOS 1.2.1011 c1193 系统及[诊断 Boot](uboot-trial-diagnostics-20261228.md)。先擦除 `userdata`，再写入 `dtbo`、`boot` 和全部 15 个 `userdata` 分片，最后执行 Fastboot 重启，所有命令成功。独立数据分区 `primary` 没有擦除或写入镜像。新系统中未创建、导入或挂载 `/vol1`，本次不验证原数据卷迁移或文件内容。

镜像 Btrfs 只读检查通过。Android sparse 镜像有 162 个 RAW chunk、零个 DONT_CARE chunk。初始系统只含官方 c1193 槽。首次向导完成管理员设置；通过 WebUI 开启测试用 SSH，并用既有工具接入测试 Wi-Fi。启动登记成功，`/dev/umi-trial-request` 可用，状态页显示 `idle`。升级前未安装 c1275。

## 官方更新与首次重启

以下时间为北京时间。15:00:15 在原厂系统更新页面确认从 1.2.1011 升至 1.2.1202。确认后只读取测试状态和日志，无手动补包、重新入队或重启。

| 时间 | 设备结果 |
| --- | --- |
| 15:14:07 | 官方更新器报告 c1275 内核包安装成功，状态页随后显示已入队 |
| 15:18:38 | 官方包安装继续完成，更新器开始运行 `postupdate`。其中 mdadm 配置触发 GRUB 探测，之后自行结束 |
| 15:23:53–15:24:30 | 正常关机期间自动转换 c1275 并写入一次性请求，暂存服务成功停止 |
| 15:25:02 | 升级后的第一份持久启动日志，之后核对启动 ID 为 `7ce1e14a-0216-40c8-bbf2-ec29f61a5b22`，命令行带匹配的 `umi.trial` |
| 15:25:31 | 健康确认服务成功结束，状态为 `confirmed`，c1275 已晋升为当前槽 |

确认后，`uname -r` 为 `6.18.18.c1275-trim`，`trim` 为 1.2.1202。当前及确认清单的 SHA-256 相同，为 `cd2fab0866c4b94ed2e48591f832feda9c72ddfc410ca9bc2c1a64a9ac2aaa21`。`previous.bin` 保留初始 c1193 清单和摘要 `9e2febb2e64596f0b78f7c8f32f40784a0245ab7b252bf7c64f09e069b5385d0`。候选 Image SHA-256 为 `9ba9d9073ee92aa26aa20b80a358ec184f95b0ee501d6b75260ec926ed1ffcac`。未残留试启动、请求、回退或待完成事务记录。WebUI 登录页返回 HTTP 200，三个核心服务运行，`dpkg --audit` 无输出，`qcom_wdt` 为 `inactive`。

OTA 前后完整 Boot 分区 SHA-256 均为 `992d4ba63b7545eee542ce333cd229f409ae8aa4ad786d41beacaeec09a2f8cb`，DTBO 分区均为 `ddeb27e95d213d4739178447b8bc33668add42988cef554de9f2b5da8dbddefd`。从网页确认到内核转正约 25 分钟。两次实测的差异不足以归因[较早一次带卷环境的首次回退](uboot-ota-reliability-20261228.md)。

```umi-evidence
level: L3
claim: 全新刷入 c1193 系统后经官方 WebUI 升级至 fnOS 1.2.1202，首次自动重启运行并确认 c1275，无人工修改更新过程
result: PASS
date: 2026-12-28
environment: Windows Fastboot、USB 管理网络、Wi-Fi 与设备官方更新器
origin: local
repository: Ben8368/sm8250-umi
branch: codex/wp13-ota-reliability
source_sha: b42054fd46ec19fb93ad03a8ec61d860be0703b8
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
linux_sha: NOT APPLICABLE: 官方 c1193 和 c1275 未提供 Linux 源码提交；BSP 源码锁为 3318f10fa28986dc5767444de585e00369c4ace3
profile: CSOT U-Boot efi-trial，fnOS 1.2.1011/c1193 至 1.2.1202/c1275
toolchain: 构建 Boot 使用 WSL GCC 13.3.0、binutils 2.42；设备构建 BSP 使用 GCC 12.2.0-14+deb12u1、GNU Make 4.3
config: Boot 工件 SHA-256 0f18705be9fdce0794e9434fefef1e6e0bd5e51833c78fd04e108da318311b7f；U-Boot 节点配置摘要 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 2026-12-28 用户授权清除测试分区并完成全新刷入后的 WebUI OTA 主线验收；本次保留 primary
artifact_sha256: ee755f15744fffae4eaa9d384896d85eeccab81c8324151e8412ff436ceb97ac
commands: Fastboot 擦除 userdata、写入 DTBO、Boot 和 sparse 镜像并重启；官方 WebUI 系统更新；SSH 只读核对确认服务、槽位、分区及内核摘要
exit: 0
scope: 全新 c1193 系统、首次设置及官方无人干预更新至 c1275；更新期间无需重刷 Boot 或 DTBO
not_covered: 已挂载非空数据卷的无人干预 OTA、另一个版本、冷启动、断电、看门狗自动复位及正式发布
```
