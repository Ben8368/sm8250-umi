# Umi UFS Qualcomm SMMU 兼容路径

日期 2026-12-23。针对[真机旁路失败](uefi-ufs-device-20261223.md)，
新增保留上下文库兼容路径。硬件返回 BYPASS 写入为 FAULT 时，只有平台明确
提供独占、静止且无陈旧转换的上下文库才可继续。实现参考
[Linux Qualcomm SMMU 处理](https://github.com/torvalds/linux/blob/v7.3/drivers/iommu/arm/arm-smmu/arm-smmu-qcom.c#L455-L475)。
当前没有已确认的 Umi 保留库编号，默认关闭此路径。

主机测试覆盖普通旁路、模拟固件替换、上下文引用冲突、非 4 KiB 布局、
寄存器拒绝、第二路失败回滚及退出恢复。模拟配置中的库编号 3 仅用于编译
和测试，不代表设备资源分配。未进行新的真机启动或刷写。

两次构建的源码工作树快照 SHA-256 为
`4365e4f6c20365aa4099ec970e0908c6a2f4d84bc44ed46a3b8b1f9c995f6728`。
本地归档保存构建日志、固件和清单。生成配置与源码一致性已复核。

```umi-evidence
level: L2
claim: 默认关闭上下文库兼容路径的 Umi UFS 固件编译
result: PASS
date: 2026-12-23
environment: Ubuntu 24.04 WSL，x86_64
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-shutdown-validation
source_sha: 2234d3eca4181f2676814c799b784f532986c97c
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64，UFS 接管，未指定保留库
toolchain: clang 18.1.3、LLD 18.1.3、GCC 13.3.0
config: 工作树快照 4365e4f6c20365aa4099ec970e0908c6a2f4d84bc44ed46a3b8b1f9c995f6728，覆盖清单 1fff5bac1d1bedee3376362024d5fd14e032ef8c020f655342edeb354a261e63
artifact_sha256: 00e17f9dd07aba1393b8a91ed7b5c7114bf40cdbe33c002fca7daa7b6f121a78
commands: tools/build/uefi.sh、test-umi-ufs.py、生成配置复核
exit: 0
scope: 固件编译及主机模拟
not_covered: 真机上下文归属、UFS 读取、EFI 交接与持久启动
```

```umi-evidence
level: L2
claim: 合成保留上下文库配置的 Umi UFS 固件编译
result: PASS
date: 2026-12-23
environment: Ubuntu 24.04 WSL，x86_64
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-shutdown-validation
source_sha: 2234d3eca4181f2676814c799b784f532986c97c
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64，合成上下文库 3
toolchain: clang 18.1.3、LLD 18.1.3、GCC 13.3.0
config: 工作树快照 4365e4f6c20365aa4099ec970e0908c6a2f4d84bc44ed46a3b8b1f9c995f6728，覆盖清单 878ae5cf56239ff269573bbe42cef794c8e40d73a945d3c926e399ebde20314e
artifact_sha256: ba0b55ed2c850ffeb0940faded9e440b0a144cdaa5f20afe4c12fccd09460bf1
commands: tools/build/uefi.sh、test-umi-ufs.py、生成配置复核
exit: 0
scope: 合成配置编译与主机模拟，未用于设备
not_covered: 实际资源归属、真机运行与启动
```
