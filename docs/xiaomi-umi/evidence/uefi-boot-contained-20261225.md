# Umi Boot 内置 fnOS 临时启动试验

2026-12-25（本机时区）。用户授权真机测试。镜像包含 EDK2、内核和
initramfs，使用 RAM FAT，没有修改 GPT 或刷写分区。

`fastboot boot` 发送与启动命令均返回 0。约 210 秒观察窗口内未收到
Umi USB ACM 日志，末尾 Fastboot 仍能枚举并响应。随后执行
`fastboot reboot` 恢复原生系统，串口记录了 `UEFI not found`、Btrfs 挂载及
`multi-user.target`。这是恢复启动的日志。该次原生启动显示
`systemd-pstore` 因 pstore 为空而跳过。没有取得试验镜像的固件日志或屏幕记录，
无法确定停在 ABL、固件入口还是后续阶段。

本地保留原始 Fastboot、USB 日志和源码工作树快照。候选基于
`8a3ea6f` 的原生 Boot，保留内核，按此前成功启动的根卷调整 Boot 参数和
initramfs 中的 fstab。固件构建没有告警，封装回读与 7 项主机测试通过。

| 物料 | SHA-256 |
| --- | --- |
| Boot 候选 | `761ef02bd2d0fdb3ffbeab1995ec84cde283a7d3d44787fcd855211cba571843` |
| 原生派生输入 | `fa48abfefd4825764b286e89959d161abafcbc9af84b8f90372e5df86186b34a` |
| 源码工作树快照 | `7b63b2dc7552c6acf6f85f1f2fd32f2d18473115edfcdf710bf9ba1232fddafc` |
| 恢复启动串口 | `efba860e8467709714e3ba176e1f4b371ee1dfdee6f6771d1b77bdada2407279` |
| Fastboot 启动日志 | `6d50b315d1fc5aafb32b08f224b182536357f00a882a2b8036c88d8b9a88ce3a` |

另备 8 MiB RAM FAT 对照镜像，沿用同一固件和 EFI 应用。它只用于观察
EFI 应用是否出现及其 RAM 几何拒绝提示，不启动 fnOS。此对照尚未上机。

```umi-evidence
level: L3
claim: Boot 内置 EDK2 与 fnOS 候选在 Umi 上临时启动到 fnOS
result: FAIL
date: 2026-12-25
environment: Windows Fastboot、USB ACM，约 210 秒观察后恢复原生启动
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-boot-embedded-efi
source_sha: 1d711df8f5a5a1285ba472a7a75589cb7aaa9620
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB，Boot 内置 RAM FAT
toolchain: Debian 12，clang 14、LLD 14、Python 3.11
config: 本地未提交修改见源码工作树快照，启用运行时复位，不启用 UFS 接管
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 用户授权上机测试并确认已进入 Fastboot
artifact_sha256: 761ef02bd2d0fdb3ffbeab1995ec84cde283a7d3d44787fcd855211cba571843
commands: fastboot boot boot.img；fastboot devices；fastboot reboot；USB ACM 当前启动日志
exit: 0
scope: Fastboot 命令成功，观察窗口内未达到候选镜像的 fnOS 启动判据
not_covered: 固件实际执行位置、持久刷写、冷启动、OTA、8 MiB 对照上机
```
