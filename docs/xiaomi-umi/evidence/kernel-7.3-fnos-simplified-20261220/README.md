# Linux 7.3.10 fnOS 硬件扩展精简

日期：2026-12-20。范围：Umi 原生 CSOT 内核补丁省略、主机增量构建及 NAS 模块包验证。前次[拆分记录](../kernel-7.3-fnos-series-20261220/README.md)保留完整补丁栈的验证范围。

## 变更

- 省略 Event Report 与 ATA 强制重启策略、Bonding 私有聚合扩展、ACPI/PCI 日志修改，减少 3 个补丁共 1,456 行。保留 Linux 原生 ATA、ACPI、PCI 和 Bonding 实现。
- `sources.tsv` 保留原始摘要并记录审阅省略理由。TRIM ACL、TRIMAFS2、Btrfs、ext4、NFS、MD/RAID、块设备提示与配额补丁继续应用。
- 锁定 fnOS 用户态的静态字符串扫描未发现所查私有接口引用，动态访问与运行时依赖仍未验证。Event Report 事件、ATA 强制停转及混速聚合的行为随省略而取消。

## 主机验证

在 Linux v7.3.10 `ea5adf2e9e933a41805de530979d773340ee0cc0` 上，实际应用入口的结果与先前独立精简候选在所有旧补丁路径上逐字节一致。13 个补丁应用成功，来源与应用记录共 126 行。补丁冲突及摘要错误拒绝测试通过。

重新生成配置后，与独立候选 `.config` 一致。相对原配置仅移除两个原本禁用的私有 Kconfig 符号。原生 Image、DTB 目标和模块增量构建成功，OpenZFS 2.4.5 增量构建及 NAS 包检查通过，628 个模块的 vermagic 匹配。模块安装首轮因非交互 SSH 缺少 `/usr/sbin` 而失败，补齐 PATH 后重试通过。

| 项目 | SHA-256 |
| --- | --- |
| `series` | `27e6d4f3c72529773bee5d121f9cdf6b721f9774f4d91e31fced5d3f0f1f0e7d` |
| `.config` | `1fae217965e01bc66567d9485712644eb8a1e541fb5e3faafd93147e80fd0857` |
| Image | `d82101046192c56eb3cee018a9d9595a04fc344cdc4cffd1f6e8e6f3242cb50d` |
| `trim-patches.tsv` | `c03353e27615b3f0f8b92ccac438004f2fec32a9f60e58df420ba2a655630229` |
| NAS 开发审计包 | `562a8a0c9b6a3ef521f66906f7addc0d88479a0a50cbea05b8355d005d0d266a` |

本地日志与审计包保存在 Git 忽略的 `out/fnos73/simplify-validation-evidence`。本次使用前次构建对象增量编译，未执行干净全量构建、fnOS 启动、存储回归或真机验收。

```umi-evidence
level: L2
claim: 省略可选扩展后的原生内核增量构建及 NAS 模块包检查
result: PASS
date: 2026-12-20
environment: Debian 12.15 x86-64 QEMU/WHPX 构建虚拟机
origin: local
repository: Ben8368/sm8250-umi
branch: codex/fnos-7.3-patch-series
source_sha: 75a6c809e4b18b9de2f256f4d5a23be51b79f15c
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
profile: csot-90 原生开发构建
toolchain: GCC 12.2.0、GNU ld 2.40、GNU Make 4.3、DTC 1.6.1、pahole 1.24
config: SHA-256 1fae217965e01bc66567d9485712644eb8a1e541fb5e3faafd93147e80fd0857
artifact_sha256: 562a8a0c9b6a3ef521f66906f7addc0d88479a0a50cbea05b8355d005d0d266a
commands: apply-compat.sh；make olddefconfig；make qcom/sm8250-xiaomi-umi-csot.dtb Image modules；OpenZFS make；check-umi-nas-package.sh
exit: 0
scope: source_sha 为补充本记录前的项目 Git tree；原生增量构建与 NAS 包检查
not_covered: 干净构建、fnOS 用户态运行、真机存储与恢复、OTA
```
