# Umi UFS 接管候选构建

日期：2026-12-23
范围：活动链路适配的主机构建与回归。

2026-12-23，本地工作树构建。原始构建日志、固件、GPT 夹具和工作树快照保存在
本机 `out/umi-ufs-build-20261223-final/`。快照包含基线补丁与未追踪文件，
构建清单记录各覆盖文件摘要。

| 物料 | SHA-256 |
| --- | --- |
| 工作树快照 | `2b7ed1bc809157998e66962f79a7c46aa6d903d69b5f932803e3e327204d016d` |
| FD | `c1d5ef624e3f8536519717bbc493579d86c2a32e2a5448b2296b3fe151e45a71` |
| 覆盖清单 | `2386ddbdc100c15f7a67dd236fce8c02703e4abf60cbf9b9bbee3c3232e54f05` |
| GPT 文件夹具 | `d6d330368acef412ba1a073a887da5fae45bfa4a7eef19c75b94b78546b34eb0` |

主机回归覆盖控制器拒绝条件、MMIO 边界、退出时停止 DMA、缓冲区映射与
固件接线。检查固件卷中 Umi、UFS、SCSI 和分区驱动的 GUID，产物摘要通过。
完整主机 CI 检查与无 fnOS 输入的 CI 构建配置均通过。

```umi-evidence
level: L2
claim: Umi UFS 活动链路接管适配与 EDK II 存储栈编入固件
result: PASS
date: 2026-12-23
environment: Ubuntu 24.04 WSL，x86_64
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-shutdown-validation
source_sha: 2234d3eca4181f2676814c799b784f532986c97c
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64，原生 fnOS ESP，UFS 身份 DMA 接管
toolchain: clang 18.1.3、LLD 18.1.3、GCC 13.3.0
config: 工作树快照 2b7ed1bc809157998e66962f79a7c46aa6d903d69b5f932803e3e327204d016d，覆盖清单 2386ddbdc100c15f7a67dd236fce8c02703e4abf60cbf9b9bbee3c3232e54f05
artifact_sha256: c1d5ef624e3f8536519717bbc493579d86c2a32e2a5448b2296b3fe151e45a71
commands: tools/build/uefi.sh、tools/verify/ci-check.sh、test-umi-ufs.py、固件卷 GUID 与 SHA256SUMS 核验
exit: 0
scope: 本地编译、主机模拟与固件卷检查，源码基线带工作树修改
not_covered: 冷启动供电时钟 PHY、SMMU 身份映射、真机 UFS 读写及启动
```
