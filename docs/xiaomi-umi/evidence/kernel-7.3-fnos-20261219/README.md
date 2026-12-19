# Linux 7.3.10 原生 fnOS 兼容栈迁移

日期：2026-12-19。范围：本地 ARM64 CSOT 90 Hz 开发构建及 fnOS 私有兼容栈的主机验证。项目先以 `8ba7f963ddeb2c37a2bbdd41113a9f3e4e1706f1` 加本轮改动完成全量构建，随后同步用户新提交 `0d6e696a957b6c93c4059f08ee2d24641e487e0c` 的 PPS 电压限制修复。Linux [v7.3.10](https://github.com/gregkh/linux/tree/v7.3.10)（`ea5adf2e9e933a41805de530979d773340ee0cc0`）。本记录接续[7.3.9 lab 审计](../kernel-7.3-20261219/README.md)。

## 来源与移植

- 以 v6.18.68 对应的原始受影响文件构建对照树，按照项目现有顺序重放 TRIM 社区快照 `6e24d881` 的 110 项补丁和三项本地修复。该对照树用于提取完整下游差异；未把它认定为新的上游提交或成品内核。
- 7.3.10 采用原生 Btrfs，保留上游 VFS 委托、目录操作及锁定接口。重基后的 TRIM ACL、flags、回收站、TRIMAFS2、NFS、unused-space hint、recvfile 及 MD DFR、resync-hint、llbitmap、fast-discard 进入独立发行版补丁。
- 原 MD 和 Btrfs 私有 ABI 与已有磁盘数据的兼容性需做运行时回归。保留 7.3 reshape 检查点安全逻辑，省略按未持久化位图跳过 reshape 的旧快捷路径；llbitmap 的私有 resync-mode 取代上游 lazy-initial-recovery 路径。按 Umi 支持范围省略 x86、AZW ACPI、AMD IOMMU 与 Motorcomm/Realtek 有线网卡专用补丁。
- 对照核实：MD v1 superblock UAPI、TRIM ACL、TRIM ACL xattr 数据结构、TRIM flags 四份 UAPI 头文件逐字节相同；`FAN_DELETE_PERM`、`FIHINTUNUSED` 定义和 llbitmap 持久化状态编码相同。三个 Btrfs qgroup ioctl 都在 quota root 开启事务；保留原生 Btrfs 替换文件 extent 的 inode 更新错误事务中止逻辑。
- 开发构建入口默认自动选择最高正式 7.3.y；显式 `auto-6.18` 继续使用旧兼容栈。7.3 原生暂存通过 113 项原始输入摘要与累积补丁的正向检查，未知新 Stable 上下文冲突停止构建。
- OpenZFS 锁保持 2.4.5，官方归档 SHA-256 `d67b9492c4457e0825fe9265e5a5fd4d7563b0d0a75ca91e5bcf9674f1d3dfec` 已按字节验证，归档 META 声明 Linux 最大版本 7.3。

## 已取得的主机结果

Debian 12 x86-64 QEMU 虚拟机，GCC 12.2.0、GNU ld 2.40、GNU make 4.3、DTC 1.6.1、pahole 1.24；Recovery 使用 Go 1.23.5 及 QEMU ARM64 user-mode。原生构建未加载实验性 RX 配置。

| 环节 | 实测结果 |
| --- | --- |
| 自动选源 | Stable 维护者镜像的实际 `query auto` 返回 7.3.10 及上述 Linux commit；离线 pin 构建使用同一提交 |
| TRIM 与 MD 对象 | VFS、TRIM ACL、TRIMAFS2、Btrfs、ext4、NFS、block 及 MD/DFR/RAID 对象编译通过 |
| 可选编译 | 单独启用 EVENT_REPORT、ATA_FORCE_MANAGE_RESTART、BONDING、MD_LINEAR、DM_RAID、GFS2_FS 的受影响对象均编译通过；这些配置不属于当前原生 profile |
| DTB | 正常原生构建入口通过 90 Hz CSOT 编译 DTB 校验并生成 ABL DTB |
| 初次 Image 与 modules | 正常原生构建入口退出 0，生成 Image 与 626 个内核模块 |
| 新 PPS 修复重放 | 从准确新提交重新暂存并运行更新后的充电源码检查，完整暂存源码清单仅 `drivers/usb/typec/tcpm/tcpm.c` 摘要改变；平台与 TRIM 清单、构建输入清单逐字节相同；按该源码重新链接 Image，新 Image 摘要见下表 |
| OpenZFS 与模块安装 | OpenZFS 2.4.5 对同一 7.3.10 源码树与构建产物编译成功，`spl.ko`、`zfs.ko` 进入安装目录；合计 628 个模块（626 个内核模块加 2 个 OpenZFS 模块），逐模块 vermagic 均为 `7.3.10-csot-sm8250 SMP preempt mod_unload aarch64` |
| NAS 模块包检查 | `tools/verify/check-umi-nas-package.sh` 对原生审计包退出 0：内置 TRIM ACL/TRIMAFS2/MD DFR/MD llbitmap/Btrfs/ext4 配置、4 个内置 MD personality 及 nfsd、openvswitch、drivetemp、spl、zfs 的 vermagic 通过 |
| 主机检查 | Linux `ci-check.sh` 退出 0（使用前轮已有 CPython 3.11.14 tarfile 兼容模块）；直接使用旧 Debian Python 3.11.2 未提供 tarfile `filter` 时回归失败。Windows Python 3.14.10 的内核 Release 回归独立通过 |
| RAM Recovery | 最终原生 `.config` 的内置能力检查、ARM64 Go 测试和 Python 主机至 ARM64 集成 6 项测试通过；未启动 Umi |

## 来源与证据摘要

| 文件 | SHA-256 |
| --- | --- |
| 7.3 fnOS 累积补丁 | `f434a141ec8df7c548468f422a3db104c2da7df044ae487e0cfed5587fdbc42d` |
| 原生 TRIM 应用清单（114 行） | `c3f6f099d12006928c53a543be9023fd19f55710ed4aa2d1ec8630e2fe3a35a3` |
| 初次原生暂存源码清单 | `dbfe2f42c3f31c19aacccdd66ffc5114c4042cd741d11538a9309263e2cc5acc` |
| 新 PPS 修复后的原生暂存源码清单 | `de85f752f55985b396de22d0ffa746e2598d69f033cede74b9676eea249d3315` |
| 初次 Image（新 PPS 修复前） | `ffa1dff9f78d23fef528a945206650403afce3a72f640611c16ad1711d45dddc` |
| 最终 Image（新 PPS 修复重放后） | `d601a80b75dbc94d2d4c1a790e126f83a323bb4468f75015b3984c550502f3ba` |
| 构建输入清单 | `139400cf573ea77f01308b9af05dddbf085865c18a093916d7f988f3967e43ac` |
| 原生有效配置 | `ba7ea232bc7fe8308f4486f49c4241a0f582910bafa4c0fdbd014af2c8d1bbd2` |
| ABL DTB | `beeede2131d52dfd2f6085c7a93f3d33203e2423ed1aee52d8205bcedf32c308` |
| 原生 NAS 审计包（Image、模块与清单） | `f5e59cb9039c0cc861039003b8381c2ec3aeb7020a934a8b6c645ad53c9948a7` |
| OpenZFS `spl.ko` | `dad99660ba4b213c77e3aaa61abd6de84fb9318eba852526cfd1d104bb78271b` |
| OpenZFS `zfs.ko` | `6c14452b6cb6531f6ee18e6e0656ac8707f4d3ff84163bfc7f5e88c8ed780978` |

本次主机构建的产物为未提交源码的本地开发验证，未加载到真机，也未组装 fnOS 用户态镜像；真机 L3、存储与权限运行时、OpenZFS 池导入、OTA 和正式发布各自独立待验收。本地原始日志、清单和产物保留于 Git 忽略的 out/fnos73/evidence。
