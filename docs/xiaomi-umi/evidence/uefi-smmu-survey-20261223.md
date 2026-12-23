# Umi SMMU 只读调查

日期：2026-12-23

范围：Umi CSOT 临时启动与调查日志完整性。

2026-12-23 使用 Fastboot 临时启动，不写入分区。用户确认随后进入 fnOS。
固件卷包含 `UmiSmmuSurveyDxe`，启动日志确认驱动被加载。调查只读全局
寄存器，未访问或修改上下文库，也未启用 UFS 接管。

## 结果与限制

ramoops 中可读的记录如下。

```text
UMI_SMMU_SURVEY begin
UMI_SMMU_SURVEY CR0=00250406 ID0=4C017E57 ID1=6000004A
UMI_SMMU_SURVEY slot=4 SMR=84020820 S2CR=00000004 UFS=0
```

结束行在原始日志中为 `UMI_SMMU_SUBVEY edd grotps=87 active=1`，存在字符
损坏。该行看似对应 87 组和 1 个有效条目，完整帧校验退出 1，不能将其视为
通过的完整调查。损坏原因尚未确定。可读的第 4 号条目未匹配两个 UFS SID。
非安全世界视图无法证明任何上下文库归 UFS 独占，现阶段不指定库号。

原始 ramoops、构建日志、镜像和工作树快照保存在本机
`out/umi-ufs-device-20261223-18/`。后续主机校验器对损坏结束行返回失败。

| 物料 | SHA-256 |
| --- | --- |
| RAM 镜像 | `8b07933f605ba3366749602fefc2d7f7a395399ff0254c4329fb6b9a45ec52d2` |
| FD | `adb040453dc0b9f08e01beafb3ca92e622cc070a4561f6c445d5fd3c3b7f8f1b` |
| 覆盖清单 | `0634f9ae54d2b69d5ddd037ee0f67425ffc52003106474b58c2c3be038b7ec4f` |
| 工作树快照 | `b946db055f19f298e5c140a1bbaa19584edfd6aee45ee263930e7876320e54ce` |
| ramoops | `ce2ad7086903efd17e3da93c42a7c572a05818c49f81df75e5fffa434e3f2300` |

```umi-evidence
level: L2
claim: Umi SMMU 只读调查驱动编入固件并打包
result: PASS
date: 2026-12-23
environment: Ubuntu 24.04 WSL，x86_64
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-shutdown-validation
source_sha: a2e796ceedfef11a8b93e04cd6e31e94a2dcbe24
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64，原生 fnOS RAM
toolchain: clang 18.1.3、LLD 18.1.3、GCC 13.3.0
config: UMI_EFI_SMMU_SURVEY=1，工作树快照与覆盖清单见上表
artifact_sha256: 8b07933f605ba3366749602fefc2d7f7a395399ff0254c4329fb6b9a45ec52d2
commands: tools/build/uefi.sh、package-linux-efi.py、固件卷 GUID 与摘要检查
exit: 0
scope: 固件编译、调查驱动固件卷检查及 RAM 镜像校验
not_covered: 上下文库独占、UFS 数据读取和持久启动
```

```umi-evidence
level: L3
claim: Umi CSOT 调查日志完整帧通过校验
result: FAIL
date: 2026-12-23
environment: Umi Fastboot 临时启动、SSH、ramoops
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-shutdown-validation
source_sha: a2e796ceedfef11a8b93e04cd6e31e94a2dcbe24
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64，原生 fnOS RAM
toolchain: clang 18.1.3、LLD 18.1.3、GCC 13.3.0
config: UMI_EFI_SMMU_SURVEY=1，工作树快照见上表
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 用户授权临时启动 UEFI 验证
artifact_sha256: 8b07933f605ba3366749602fefc2d7f7a395399ff0254c4329fb6b9a45ec52d2
commands: fastboot boot 返回 0；verify-umi-smmu-survey.py 返回 1
exit: 1
scope: 调查驱动加载并输出部分可读记录，完整帧因结束行损坏未通过校验
not_covered: 上下文库独占、UFS 数据读取和持久启动
```
