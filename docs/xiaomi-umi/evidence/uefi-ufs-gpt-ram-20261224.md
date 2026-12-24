# Umi UFS GPT 探针与 ESP 候选主机验证

日期：2026-12-24
范围：WP-12 的两种固件配置、主机回归与镜像封装。

GPT 探针通过固件卷启动，RAM FAT 根目录回读只有 `LINUX.EFI` 与 `INITRD.GZ`。
另设 ESP UUID 构建物理 ESP 启动选项，以文件型 GPT/FAT32 镜像核对主备 GPT 元数据
和 ESP 内容。两次构建均校验 Umi 固件与子模块锁、固件卷的应用及 UFS 适配器 GUID、
产物清单与摘要。回归覆盖 DMA 停止超时后保留 SMMU 路由、停止后拒绝寄存器写入，
以及 RAM FAT 回读时拒绝额外的 EFI 启动目录。

工作树补丁、编译与封装日志、固件卷和镜像保存在本机 `out/uefi-wp12-20261224/`。

| 物料 | SHA-256 |
| --- | --- |
| 工作树源码补丁 | `c19e15b7b5ceb148bbfd1434d27b0c84be9b7f35f99455711307a89b9b22a249` |
| fnOS Android v2 boot 输入 | `f73d47bb33edf8ee35410caceb5bc9d451a5996be08a0e8cc7bd22e9660136e6` |
| GPT 探针覆盖清单 | `2fdda08ea49b4989762733a4f58527db2283270b9b70261ed4ae33b9f015feb8` |
| GPT 探针 FD | `0d2637c683314d4ac97fd27659317e0560d46ef79fa453303f73ff79ea9622e9` |
| GPT 探针 RAM 镜像 | `8694152d08c9633432894a9748da089fbaf61f8dbfce24f74eadec35ff5134f1` |
| ESP 候选覆盖清单 | `d365b2b3261c0cc36d28c4f56a733d95ec5645ac68d5bc4d487f4375116ec600` |
| ESP 候选 FD | `c0f959073528810894e49450a1bb9fdffdee1d55cb33a0ce6956d8ed43a1d2a2` |
| GPT/FAT32 文件夹具 | `82bedb62f32410b80c76eef45c4b586b1982e5970abc62a6125c02358b39badb` |

```umi-evidence
level: L2
claim: Umi UFS GPT 探针固件编译、Android RAM 镜像封装与回读
result: PASS
date: 2026-12-24
environment: Ubuntu 24.04 WSL2 x86_64
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-memrsv
source_sha: 10502ee5d1d05fe1c26f4cd9232b830b196a7b95
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64，原生 fnOS，GPT 探针 RAM 模式
toolchain: clang 18.1.3、LLD 18.1.3、GCC 13.3.0、Python 3.12.3、edk2-pytool-extensions 0.31.7、mtools 4.0.43、dosfstools 4.2
config: 源码基线加上表工作树补丁；UFS 接管与 EFI 运行时复位开启；未指定保留上下文库或 ESP UUID
artifact_sha256: 8694152d08c9633432894a9748da089fbaf61f8dbfce24f74eadec35ff5134f1
commands: tools/build/uefi.sh、test-umi-ufs.py、test-fnos-efi-payload.py、package-linux-efi.py 及其 --verify-only、FV 与 SHA256SUMS 核验
exit: 0
scope: 编译、固件卷、RAM 镜像回读和停止 DMA 的主机模拟
not_covered: 真机 UFS DMA 归属、GPT 读取、DMA 停止、EFI 交接、物理 ESP 与持久安装
```

```umi-evidence
level: L2
claim: Umi 物理 ESP 候选固件编译及文件型 GPT/ESP 夹具回读
result: PASS
date: 2026-12-24
environment: Ubuntu 24.04 WSL2 x86_64
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-memrsv
source_sha: 10502ee5d1d05fe1c26f4cd9232b830b196a7b95
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64，原生 fnOS，指定 UFS ESP UUID
toolchain: clang 18.1.3、LLD 18.1.3、GCC 13.3.0、Python 3.12.3、edk2-pytool-extensions 0.31.7、mtools 4.0.43、dosfstools 4.2
config: 源码基线加上表工作树补丁；UFS 接管与 EFI 运行时复位开启；ESP UUID 为合成值，未指定保留上下文库
artifact_sha256: 82bedb62f32410b80c76eef45c4b586b1982e5970abc62a6125c02358b39badb
commands: tools/build/uefi.sh、test-physical-esp.py、package-fnos-esp.py、FV 与 SHA256SUMS 核验
exit: 0
scope: ESP 模式固件编译、固件卷与文件型 GPT/ESP 回读
not_covered: 实机 UFS 读取、物理 ESP 引导、GRUB 与持久安装
```
