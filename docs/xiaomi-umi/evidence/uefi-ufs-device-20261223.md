# Umi UFS DXE 临时启动验证

日期 2026-12-23。测试使用临时 Fastboot 启动，未写入分区。用户确认手机进入 fnOS。持久安装和 GRUB 未验证。

## 真机结果

Umi CSOT 上 Fastboot 返回 0。固件尝试连接 UFS 时，SMMU 的 ID0 为
`4C017E57`，CR0 为 `00270406`。SID `E0` 的 SMR 写入后读回
`800000E0`，S2CR 读回 `00020000`，即故障路由。驱动拒绝继续，
EDK II 的 PreHce 返回 Unsupported。启动随后回退到原生 Linux，
内核初始化 UFS 并挂载根文件系统。此次没有通过固件 UFS 读取或 EFI 交接。
Linux 的启动日志与用户看到的 fnOS 界面共同确认回退启动。

本地原始启动日志 SHA-256 为
`99cd161e93f6148e743e2667df692651872dc7f773589f9a671c5b39f068bd7c`。
原始日志、镜像和工作树快照保存在本地测试归档，未随仓库分发。

```umi-evidence
level: L3
claim: Umi CSOT 临时启动中的 UFS DXE 接管与 EFI 交接
result: FAIL
date: 2026-12-23
environment: Umi ABL Fastboot 临时启动，fnOS 内核日志与用户屏幕确认
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-shutdown-validation
source_sha: 2234d3eca4181f2676814c799b784f532986c97c
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64，原生 fnOS，临时 UFS 接管
toolchain: clang 18.1.3、LLD 18.1.3、GCC 13.3.0
config: 工作树快照 e5fe8e73cd8d22a6b9ba14e8a2bdad4970d816aa8f4ffd29c2e34f099d266ff1，覆盖清单 e41c2dd0820611a8731a72bc3b10d46437f5a4696467f80ac31844192df6ea56，FD 390ba2175da0d8a83dbb6e5f13835f5ba2705c606963fdd743509f66d0a65a49
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 用户在本次会话授权临时启动 UEFI 验证
artifact_sha256: 3a7214b9f02b32128e36141aad421bbebca0242f2048a5408c68e86bf637a691
commands: fastboot boot Umi-UFS-gpt-ram.img；启动后只读采集内核日志
exit: 0
scope: Fastboot 命令成功，固件接管失败，原生 Linux 回退成功
not_covered: 固件 UFS 数据读取、EFI 交接、物理 ESP、持久启动
```

## 修正后的主机构建

后续修正会在启用 SMR 匹配前读取 S2CR，旁路被拒绝时立即回滚。
主机模拟验证了拒绝旁路时不会启用匹配。新构建通过编译和镜像校验，
尚未在真机重测。真机观察与 [Linux Qualcomm SMMU 实现](https://github.com/torvalds/linux/blob/v7.3/drivers/iommu/arm/arm-smmu/arm-smmu-qcom.c#L455-L475)
描述的旁路写入行为一致。该实现使用保留上下文库模拟旁路。UEFI 阶段尚无
证据表明哪个上下文库归此驱动独占，后续需要平台提供可用的映射接口或明确的资源归属。

```umi-evidence
level: L2
claim: Umi UFS 旁路拒绝保护的固件编译与镜像检查
result: PASS
date: 2026-12-23
environment: Ubuntu 24.04 WSL，x86_64
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-shutdown-validation
source_sha: 2234d3eca4181f2676814c799b784f532986c97c
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64，原生 fnOS，临时 UFS 接管
toolchain: clang 18.1.3、LLD 18.1.3、GCC 13.3.0
config: 工作树快照 c8c505ef44429d91ff87b598f298ffc84bb08304aa1043599986b95db78b58ce，覆盖清单 1c0786e93919eb67622c76b7365f5b3e7a8dcda809777743eece35ebd4d5a1c3，FD 054549e45444876cb49679dbec20d79dd4e0af58dacc8e678b73b5b177676688
artifact_sha256: 1e33c5be6c7b97af02eb8829df0949474c3de6fafe5e42e8505575d59c8fa65c
commands: test-umi-ufs.py、tools/build/uefi.sh、package-linux-efi.py 及其 --verify-only
exit: 0
scope: 主机测试、固件编译、RAM 镜像打包和校验
not_covered: 修正后的真机运行、固件 UFS 读取、EFI 交接与持久启动
```
