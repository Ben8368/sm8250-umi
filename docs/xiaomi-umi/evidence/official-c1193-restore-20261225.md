# 官方 c1193 验收改动恢复复核

日期：2026-12-25
范围：设备重启后恢复 RAM 验收期间的模块、网络文件和 U-Boot 清单

设备重新就绪后通过 SSH 连接，确认已重启到原生 `7.3.10-csot-sm8250`，Boot ID
为 `7e6b0cab-c019-40c8-8669-100a8a1d51c0`。使用设备上保留的
`/var/tmp/umi-c1193-acceptance-a6/` 备份恢复：

- `/usr/lib/modules/6.18.18.c1193-trim/` 恢复为备份目录，文件数均为 3,740；
- `/.umi-boot/current.bin` 与 `previous.bin` 恢复后 SHA-256 分别为
  `18c5838ac66fd0dbe8956645665fb7869d2637a5039b01923f5ddaac332169ac` 和
  `23a26da33311dee38ad8c04ed42f48da5cfc836538cfc6a8babf76b2921b37c2`，与备份一致；
- `pending.bin` 确认不存在；
- 5 个验收期间涉及的 NetworkManager、systemd 和网络脚本文件与备份逐一 SHA-256 一致。

恢复脚本退出码为 0，并执行了 `sync`、`systemctl daemon-reload`、`depmod` 和
NetworkManager 连接重载。设备未再次刷写或重启。当前 `NetworkManager-wait-online`
仍显示为 failed，这是该次原生启动的服务状态，不作为恢复失败判据。

```umi-evidence
level: L3
claim: 官方 c1193 RAM 验收期间的设备文件改动已按现场备份恢复
result: PASS
date: 2026-12-25
environment: Xiaomi Umi 原生 fnOS，SSH，Boot ID 7e6b0cab-c019-40c8-8669-100a8a1d51c0
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-fnos-efi-slots
source_sha: bced73539a91d6dade2682f419991d803c27b393
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-slots 恢复复核，原生 7.3.10 运行态
toolchain: 设备侧 coreutils、systemd、depmod、NetworkManager；未执行编译
config: 设备备份清单 `/var/tmp/umi-c1193-acceptance-a6/present.list` 与 `absent.list`
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 2026-12-25 对话中的用户设备恢复授权
artifact_sha256: 18c5838ac66fd0dbe8956645665fb7869d2637a5039b01923f5ddaac332169ac
commands: SSH、sudo 恢复脚本、sha256sum、find、systemctl、depmod、nmcli
exit: 0
scope: 备份文件与目标文件摘要、模块文件数、清单和 pending 状态
not_covered: 新一轮 c1193 启动、充电、PON reboot-mode、显示、网络时序或 OTA
```
