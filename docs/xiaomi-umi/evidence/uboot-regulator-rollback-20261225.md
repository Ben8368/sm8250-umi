# U-Boot UFS PHY 供电所有权复验

2026-12-25，Xiaomi Mi 10 CSOT。按用户授权将设备从 fnOS 重启到 Fastboot，
使用新构建执行 RAM 启动验收，结束后由 U-Boot `reset` 返回原生 fnOS。
没有写入设备分区。

## 结果

- `ufs init` 成功，DME_LINK_STARTUP 返回 `00`，链路为双通道 Gear 3。
- 两路 PHY regulator 的日志均显示 `was_enabled=1 acquired_vote=0`。
  这确认初始化保留了启动阶段已存在的 enable vote，且没有把 voltage
  设置或其他返回值误报为新增的供电请求。
- `scsi scan` 找到 6 个 LUN，userdata 为 `scsi 0:22`；`fstype` 识别
  Btrfs，`btrsubvol` 列出根子卷及两个系统子卷。
- 从 `/.umi-boot/probe.bin` 读取 4 MiB 后，U-Boot CRC32 为 `facc59b2`，
  SHA-256 为 `738d4a4b36e776a54bc51cb9c039539cfd096b8fcc795339eea62c0a28292e5c`，
  与 Linux 参考一致。
- 主机回归检查补丁中的状态读取、仅记录成功新增 vote、逆序释放，以及
  regulator、clock 和 probe 错误路径汇入清理标签。没有在设备上注入失败。

## 构建输入

在 Ubuntu 24.04 WSL2 构建。构建使用锁定 U-Boot revision `904d52b8cc8ae5e7983fc2a328a1fde200702c93`，
归档 SHA-256 `7113571813f7f8cfb9aa923c1845299311f4fcee04816fc1af68331f49d0050d`；
donor SHA-256 `a7e4d341e35a663683bf41a8fe99d472bc6b8568aa1b54b05901dc7e9f2d842a`；
DTBO SHA-256 `ddeb27e95d213d4739178447b8bc33668add42988cef554de9f2b5da8dbddefd`。
所有输入锁和生成清单校验通过，12 项 DTBO overlay 预检通过。

```umi-evidence
level: L3
claim: Umi CSOT RAM 启动中的 UFS PHY regulator 状态日志、UFS 与 Btrfs 只读读取
result: PASS
date: 2026-12-25
environment: Windows Fastboot 与 USB ACM；Xiaomi Mi 10 CSOT 实机
origin: local
repository: Ben8368/sm8250-umi
branch: codex/ufs-regulator-rollback
source_sha: fb5d26e49f8d70db7718608a9cb553564097ed3d
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-lab
toolchain: GCC 13.3.0、GNU ld 2.42
config: umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮用户指示构建 U-Boot、重启到 Fastboot 并验收
artifact_sha256: 86fac385c8f4dd8ec3ef4d83fbc55d80f349ee07451c89ba614e3fd91c4a7853
commands: fastboot boot、version、ufs init、scsi scan、part list scsi 0、fstype scsi 0:22、btrsubvol、bdinfo、ls、load、crc32、hash、reset
exit: NOT APPLICABLE: Fastboot 返回 0；U-Boot 命令依据串口回显和参考摘要比较判定
scope: 两路预先启用 PHY 供电不新增 vote；UFS 初始化、userdata Btrfs 与 4 MiB 文件摘要一致
not_covered: 故障注入和设备端回滚、Linux EFI 交接、断电冷启动、Boot 分区写入
```

本地构建清单 SHA-256 为
`2f2e41d47b8a042659c0882cadce4cfaba73c8ffa2577cd1fe4b9822e23d8d6f`。
串口日志 SHA-256 为
`45d76ff8d4d16fe88ba2a14e3b61da256c282fde28984b3304685522850dfb4a`；
探针日志 SHA-256 为
`993b2f0796dea759d106ea2da4af67b2a3181dc74cb13f7a1458fdbf88971559`。
原始日志和构建目录保存在本机 `out/umi-uboot-regulator-fix-20261225/`。
