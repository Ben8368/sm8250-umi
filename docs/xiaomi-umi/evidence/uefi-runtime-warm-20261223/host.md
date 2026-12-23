# UEFI 运行时温复位主机验证

日期：2026-12-23

范围：使用 7.3.10 generic CSOT 内核构建温复位候选并在 QEMU 检查 EFI 跟踪。

源码基线为
`de0800eb0e45739e9a383f9b6fbb5709e6ce4347`，构建使用未提交的工作树改动。
本机保存了对应的 `source.patch`，摘要见下方记录。该补丁包含代码、测试和说明，
不含本文及归档索引。固件构建日志另记录了实际输入文件的摘要。

EDK2 编译、Umi Android RAM 包与 virt FAT 封装回读通过。QEMU 使用自身的
EFI 固件和带外层 FAT 的 virt 夹具。串口依次记录温复位请求、
`umi_efi_reset_type` 的 `type=1` 和 `umi_efi_reset`。日志未记录 Linux
后备重启。跟踪校验器和探针守卫测试通过。

| 产物 | SHA-256 |
| --- | --- |
| source.patch | `4fd0efedf451921879c7fb688430c544afe025a72d91214be39d2d09b07f26cf` |
| Umi-EFI-Warm.img | `f27de6ff0ca0234b846ae3c5c021be9a19a0ed618b31dc2aa071d03bc7cb943d` |
| SILICIUM_UEFI.fd | `08242af91c1bb0d142a7ec5b87d1f8b06c9cc4d0100502d7ddbac28ea36ee4fd` |
| firmware.log | `1c0434eb522bb3d9b53dcfc82936c84e28143884b3e0c4420af883e36e6a8ed7` |

```umi-evidence
level: L2
claim: 温复位候选完成固件编译、封装回读与 QEMU EFI 类型跟踪
result: PASS
date: 2026-12-23
environment: WSL2 Ubuntu 24.04 x86_64，QEMU 8.2.2 virt，使用自身 QEMU_EFI.fd
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-runtime-power
source_sha: de0800eb0e45739e9a383f9b6fbb5709e6ce4347
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64，generic CSOT
toolchain: clang 18.1.3，Python 3.12，QEMU 8.2.2
config: source_sha 为基线，另应用本文列出的 source.patch；UMI_EFI_RUNTIME_RESET=1，UMI_EFI_RUNTIME_WARM=1
artifact_sha256: 60952a918dde6faf1d54da9498280506de4d422c900c518240b281775b03c4cc
commands: tools/build/uefi.sh, package-linux-efi.py --runtime-reset --runtime-warm --verify-only, capture-linux-efi-qemu.py --fat --outer, verify-runtime-warm.py
exit: 0
scope: 真实 EDK2 编译、Umi 与 virt 封装回读、QEMU 自有固件的 Linux EFI 温复位类型和入口跟踪
not_covered: Umi 真机温复位、物理复位方式、EFI 关机、持久安装
```
