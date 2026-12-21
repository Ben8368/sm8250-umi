# 2026-12-21 Linux 7.3.10 TRIM 卷登记与应用安装回归

日期：2026-12-21

范围：一台 Umi CSOT 的既有原生 fnOS 1.2.1011 数据卷、Boot 局部更新、CoreMark 1.5.47 安装与启动，以及隔离的 QEMU 权限回归。

## 故障与修复

原运行镜像源码 `165c9bbb55bf6cac86fdb3279b828f2d3131adf4`，本地内核包 SHA-256 `7c3cb8693b1debe376d3df58d1c496c89ec3c45f4b7085befcdfb4c9231524e4`。应用中心于 18:02 下载并解包 CoreMark 1.5.47，随后 `install_init` 返回权限拒绝（错误码 10237）。同一安装账号进入 `/vol1` 和执行安装脚本均失败，卷挂载内核日志为 `dentry 'vol1' type: 0`。PID 1 的根为 Btrfs，PID 2 的根为 nullfs。

7.3 将内核线程隔离于私有 nullfs。卷识别使用 `userspace_init_fs` 跟踪用户态根文件系统，将 `/vol1` 登记为相应卷类型，继续遵守既有目录遍历、读写和执行 ACL 规则。修复补丁 SHA-256 为 `68712858b489be7d53f15edb849a7f2c1b9f911ec9116e1a0cb02c376f617eb5`。

## 本地构建与 QEMU 回归

Ubuntu 24.04 WSL 中运行完整 `tools/verify/ci-check.sh` 并返回 0。Linux `v7.3.10`（`ea5adf2e9e933a41805de530979d773340ee0cc0`）的原生 CSOT 开发内核编译通过，Image SHA-256 `49e5941ed46c2b1ae68fba43aeca5c16d8705928ed93566eb4e1358d24aee8f9`。与已启动的基线内核相比，`.config`、内核 release、DTB 及排序后的 Module.symvers 一致。Boot 复用基线 ramdisk 与根卷 cmdline，保持 DTB 字节一致。

开发构建的 `project.sha` 记录构建前基线 `a8396bbb6c5183b30569d76bec2749d4dc620513`；实际使用四个修改文件，其内容与后续提交 `12f0e46ae1667a4408c686ad20f11464db848d27` 一致。编译与刷写均发生在该提交创建之前，构建为本地开发产物，尚未形成可晋升的正式内核包。

QEMU 8.2.2 x86_64 TCG 使用直接内核启动、BusyBox initramfs 切换至 ext4 根，以及两份独立的空 Btrfs trimacl 卷。运行 `probe_umi_trim_volume.py /vol1 /mnt/trim-unregistered`。基线 bzImage SHA-256 `c15bb742209301458012491d07c9ec3ddefd96a7a38d0f68e32af5e57f9cc013`，卷类型 0，探针退出 1。修复 bzImage SHA-256 `aac59009d824fe343221ce85377a0e75b55ed6c9baab20ed7c8448556312c3b0`，卷类型 1，探针退出 0。应用账号脚本执行成功，卷与下载目录列举、下载目录写入、未登记卷遍历、其他账号读取和执行私有脚本均被拒绝。该回归限定于上述模拟机权限场景。

## 真机复验

用户授权仅写入 Boot 并重启，Fastboot 写入及重启返回 0。设备报告新内核构建时间 2026-12-21 18:35:12 CST，原数据卷重新挂载，内核记录 `dentry 'vol1' type: 1`。以 CoreMark 账号执行 `cd /vol1` 和原安装初始化脚本均返回 0。

应用中心重新选择原存储空间后，18:39:17 记录 `APP_INSTALLED`，18:39:24 记录 `APP_STARTED`，安装与启动日志均为 success。WebUI 显示“打开”，ARM64 CoreMark Web 进程运行，应用中心与 Docker 服务均为 active，失败 systemd 单元数为 0。未执行跑分负载。Boot 更新后 RootFS 内的原内核包身份记录仍指向基线，实际 Boot 身份以本次镜像摘要、刷写日志及启动记录绑定。原始日志和镜像保留在本地主机 `out/umi-trim-volume-20261221/`。

```umi-evidence
level: L3
claim: 7.3.10 TRIM 卷重新登记后 CoreMark 1.5.47 安装和启动成功
result: PASS
date: 2026-12-21
environment: 小米 10 真机，现有 fnOS 1.2.1011 RootFS 与数据卷
origin: local
repository: Ben8368/sm8250-umi
branch: codex/fnos-native-cache
source_sha: 12f0e46ae1667a4408c686ad20f11464db848d27
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
profile: csot
toolchain: GCC 13.3.0, LLD 19.1.1
config: kernel .config SHA256 2403dfa238e30789060a124ce6315e6d443f1ffcd9fb5c46a78813da925183cb
device: Xiaomi Umi
variant: CSOT 90 Hz
authorization: 用户明确授权只更新 Boot 分区并验证安装
artifact_sha256: 661a2c8e43f54dd1885ea50298f72bdbbe0e68e1597a639b9e96a36099b71424
commands: fastboot flash boot，fastboot reboot，runuser 执行安装初始化脚本，WebUI 安装，journalctl
exit: 0
scope: 既有数据卷与 RootFS 上的 Boot 局部更新、卷登记、安装和启用观察，源码与实际开发构建字节一致
not_covered: 正式包晋升，其他应用，跑分，完整存储恢复与非空卷 OTA
```
