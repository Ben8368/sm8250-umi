# Umi UFS SMMU 恢复加固与 bank 73 真机 GPT 探针

日期：2026-12-24
范围：SMMU 上下文恢复加固、保留上下文库 73 诊断、真机物理 UFS GPT
读取与 EFI 交接。

## 摘要

- `UmiUfsPrepareContext()` 先记录保留库的 `SCTLR`、`CBAR`、`CBA2R` 和
  全局 `ID2`，检查 U-Boot `qcom-hyp-smmu` 空闲库形状后，保存并清零
  `SCTLR`，再写入 `CBAR=0x10000` 并校验读回。真机 bank 73 的
  `SCTLR` 非零，旧代码的“`SCTLR != 0` 即拒绝”条件阻止了继续连接。
- 真机 bank 73 探针已读到并校验物理 UFS GPT：前次同路径探针的 pstore
  记录 `UmiEsp: physical UFS GPT read verified`，并看到 `SID=0xE0` 与
  `SID=0x4E0` 两个临时 bypass 路由和 `adopted idle link`。
- 固件拒绝把曾写为 `0x10000` 的 `CBAR` 恢复回 0；`UmiUfsReleaseIdentity()`
  现在对这种零原始值保留 `0x10000` 的情况保持 `SCTLR=0`，记录 bypass 状态
  并按成功收尾。最终探针随后经 EFI 启动了原生 fnOS，USB ACM 当前启动日志
  显示 `efi: EFI v2.7 by Project Silicium`、`root=UUID=35f887ff-...`、
  Btrfs 根卷挂载与 `systemd-pstore` 归档。
- 物理 ESP、持久安装、写盘和平台上下文库独占仍不在已验证范围内。

## 诊断过程

1. 早先检查要求保留库 `SCTLR == 0`，真机日志出现
   `reserved context bank 73 is active` 后退出，未能连接 UFS。
2. 保存并清零 `SCTLR` 的探针在真机通过上下文准备、两个 SID 路由和
   链路接管，pstore 确认 `UmiEsp: physical UFS GPT read verified`；随后
   因 `CBAR` 读回 `00010000` 而原始值为 `00000000`，严格恢复检查返回
   `Device Error`，Bds 回退到 ABL 原生启动。该次 pstore 串口记录存在丢字，
   `SCTLR` 打印为 `1839A710`（前次为 `1079A712`），但非零状态与后续
   `prepared reserved context bank 73` 明确。
3. 最终探针接受固件保留的 bypass `CBAR` 状态后，UEFI 完成停止与交接，
   RAM 中的 Linux EFI 负载启动原生 fnOS；本次 EFI 启动的 fnOS 遇到已知
   USB 网络问题（`umiusb0` 未取得地址），SSH 不可用，`systemd-pstore`
   已将 UEFI 日志移到 `/var/lib/systemd/pstore/console-ramoops-0`，逐行
   pstore 内容待重启回原生系统后取回。

最终探针 USB ACM 日志的关键行：

```text
Linux version 7.3.10-csot-sm8250 ...
efi: EFI v2.7 by Project Silicium
Kernel command line: ... root=UUID=35f887ff-fec3-472d-a56d-b0d3fafd70ff ...
BTRFS info (device sda34 state M): use zstd compression, level 1
systemd-pstore[368]: PStore console-ramoops-0 moved to /var/lib/systemd/pstore/console-ramoops-0
```

## 物料

本机产物位于 `out/uefi-bank73-sctlr2-20261224/` 与
`out/uefi-bank73-sctlr3-20261224/`。

| 物料 | SHA-256 |
| --- | --- |
| 代码提交 | `c2c31a7a82bae5b440038bf7606152756f3ab34a` |
| 最终 bank 73 GPT 探针 RAM 镜像（sctlr3） | `3b4ed9b8729de115f91b34110b84535969ddca1a412b7611b0fbfeff5effa913` |
| sctlr3 首次 USB ACM 日志 | `379f9db9d34e5ec100fbe5f164bc2feda09da04e7a268648c3c8173da25ec7f9` |
| sctlr3 后续 USB ACM 日志 | `be4a95521b70852abc9c58240371262f560461469024f38576153895ffd610dd` |
| 上一版严格恢复探针镜像（sctlr2） | `b298f3dc713fa8875ebc43e7407d18ee4936f5dac506d629b9ff156d925d3a30` |
| sctlr2 pstore 原始文件 | `0d0cf210ecf3def24f04564877d745f18dca918b68e4ffcaf012bcd5e68d2148` |

```umi-evidence
level: L2
claim: Umi UFS 恢复加固、控制器停止路径与 bank 73 探针通过主机回归和固件封装校验
result: PASS
date: 2026-12-24
environment: Ubuntu 24.04 WSL2 x86_64
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-ufs-bank73-probe
source_sha: c2c31a7a82bae5b440038bf7606152756f3ab34a
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64，原生 fnOS，GPT 探针 RAM 模式，保留上下文库 73
toolchain: clang 18.1.3、LLD 18.1.3、GCC 13.3.0、Python 3.12.3、edk2-pytool-extensions 0.31.7、mtools 4.0.43、dosfstools 4.2
config: 源码 c2c31a7；UFS 接管与 EFI 运行时复位开启；保留上下文库 73；未指定 ESP UUID；原生 fnOS 输入 out/flash-pr29-7671ed1/boot.img
artifact_sha256: 3b4ed9b8729de115f91b34110b84535969ddca1a412b7611b0fbfeff5effa913
commands: python3 -B boot/loaders/edk2/test-umi-ufs.py；python3 -B boot/loaders/edk2/test-fnos-efi-payload.py；tools/build/uefi.sh；boot/loaders/edk2/package-linux-efi.py 及 --verify-only；git diff --check
exit: 0
scope: SCTLR/CBAR 读回与回滚、S2CR 类型位比较、bypass CBAR 保留、控制器停止超时日志、bank 73 固件编译、RAM 镜像封装回读
not_covered: 真机硬件状态、平台上下文库独占、物理 ESP 与持久启动
```

```umi-evidence
level: L3
claim: Umi bank 73 UFS GPT 探针在 CSOT 真机读取物理 UFS GPT 并经 EFI 交接启动原生 fnOS
result: PASS
date: 2026-12-24
environment: Xiaomi Mi 10 (umi) CSOT，Fastboot 临时 RAM 启动
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-ufs-bank73-probe
source_sha: c2c31a7a82bae5b440038bf7606152756f3ab34a
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64，原生 fnOS，GPT 探针 RAM 模式，保留上下文库 73
toolchain: clang 18.1.3、LLD 18.1.3、GCC 13.3.0、Python 3.12.3、edk2-pytool-extensions 0.31.7、mtools 4.0.43、dosfstools 4.2
config: 源码 c2c31a7；UFS 接管与 EFI 运行时复位开启；保留上下文库 73；未指定 ESP UUID；原生 fnOS 输入 out/flash-pr29-7671ed1/boot.img（SHA-256 d1df9fe38df72d520b716525a20fa5a0c715740a6c53b7535ee133894853f6b2）
device: Xiaomi Mi 10 (umi)
variant: CSOT
authorization: 2026-12-24 用户会话授权：Fastboot 临时启动、原生 fnOS SSH 诊断与设备重启
artifact_sha256: 3b4ed9b8729de115f91b34110b84535969ddca1a412b7611b0fbfeff5effa913
commands: fastboot boot out/uefi-bank73-sctlr3-20261224/umi-ufs-bank73-sctlr3-gpt-ram.img；COM11 UMI_JOURNAL 当前启动日志采集
exit: 0
scope: 真机物理 UFS GPT 读取（前次同路径 pstore 直接确认）；bank 73 上下文与临时路由收尾；RAM FAT 经 EFI 启动原生 fnOS（EFI v2.7 by Project Silicium、root=UUID=35f887ff-fec3-472d-a56d-b0d3fafd70ff、Btrfs 挂载、systemd 启动并归档 pstore）
not_covered: sctlr3 的 pstore 逐行 UEFI 日志待重启后取回；物理 ESP、持久安装、写盘与平台上下文库独占未验证
```