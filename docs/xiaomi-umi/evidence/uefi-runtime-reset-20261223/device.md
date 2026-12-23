# Umi EFI Runtime 冷重启复验

日期：2026-12-23

范围：第二版 Runtime 候选在一台 Umi CSOT 上临时启动，复核最终 EFI 内存图、进入 EFI `ResetSystem()` 并冷重启至原系统。两轮复用 [自动选版的 7.3.10 通用内核](../uefi-linux-73-20261223/README.md)，Image SHA-256 为 `c986861c5b7f31f1902b210e9669547d9e38fe3b5bac1884bb9c397f320b982d`。

## 修正与主机验证

[首轮](first-attempt.md)发布了 Runtime MMIO 页，但只在虚址转换事件后允许访问。真机进入 EFI 复位入口后返回，随后执行 Linux 的 `do_kernel_restart`。本轮使用的 arm64 EFI Stub 在该配置下可沿用恒等映射，跳过 `SetVirtualAddressMap()`。第二版在页完整发布后支持恒等映射，也在收到虚址转换事件时逐页转换。发布或转换失败时禁用库中的 Runtime MMIO 访问。早期 [RAM1](../uefi-linux-ram1-20261223/device.md) 的首次分页异常没有留存 PC/FAR。

主机夹具通过恒等映射、非连续虚拟页、发布回滚和转换失败四项。固件编译、Android v2 与 FAT 回读、归档 DTBO index 11 的 `--protect-live` 预检均通过。默认 `efi=noruntime` 候选也通过封装回读。QEMU virt 8.2.2 使用自己的 AArch64 EFI 固件，SHA-256 为 `d2d1228a664adbaed2148c2661e30c930af9bf09f03b6d5aa2a8bbc9cb5cab43`，以表中 FAT 启动到 PID 1，在 40.608127 秒捕获 `umi_efi_reset` 后以 0 退出。QEMU 覆盖 Linux EFI 调用与探针路径；Umi 复位库由主机夹具和真机覆盖。

## 真机结果

- 主机时间 UTC+8 12:19:31 开始 `fastboot boot`，12:19:33 成功。COM7 于 12:19:43 枚举，收集 17 份完整报告，逐帧校验退出 0。最终 EFI 表共 75 条描述符，其中 6 条 `UC|RUNTIME` MMIO 描述符合计覆盖 7 页。21 个固定保留区全部匹配。Linux 为 fastrpc 分配 32 MiB，区间为 `[0xde000000, 0xe0000000)`。
- 逐页核对地址为 `0x0c264000`、`0x0c40a000`、`0x0c440000`、`0x0c441000`、`0x0c6d0000`、`0x0e600000`、`0x146bf000`。
- PID 1 执行普通重启，走默认 `EfiResetCold` 路径。COM7 于 12:20:17 断开，COM11 于 12:20:43 枚举已安装系统，内核为 `7.3.10-csot-sm8250`。从原系统只读取回本次归档的 `console-ramoops-0`，共 76,227 字节，远端与主机摘要一致。主机与原系统时钟不同步，使用候选命令行、跟踪点及归档事件关联本轮启动。
- ramoops 第 853 行记录 `[   37.074701] reboot: Restarting system`，第 854 行记录 `[   37.082315] umi_efi_reset: (virt_efi_reset_system+0x0/0x128)`。完整归档中未见 `umi_restart_fallback`、分页异常或 EFI 调用失败。两轮使用相同内核和探针，首轮已捕获 `do_kernel_restart`，第二轮在 EFI 调用后恢复原系统。两轮均为 RAM 临时启动，无分区刷写。

本地 `out/uefi-linux-73-runtime-r2/` 保存构建记录与产物，子目录 `device-20261223-121901/` 保存命令退出码、原始串口数据、内存图校验、ramoops 和 `SHA256SUMS`。

| 文件 | SHA-256 |
| --- | --- |
| `Umi-Linux-EFI-73-Runtime.img` | `0a5bf51632e6d44f245639ba92981ee0dbcf4a258b4f17b6ea9a503c7d210c43` |
| `edk2-build/SILICIUM_UEFI.fd` | `594bff57438d6bd5a9fbf6519c9f76fa042c8455d8111ac2db589a3924027128` |
| `edk2-build/overlay-manifest.json` | `f8eda0c1a963c0f1993cce31eb87fafc54805f23f4fbc35fd990277154a9f360` |
| `source.patch` | `7eb7a6befd261075a707cb72a8b3fdcec207948d0c9901de15d0ba0a9b94e420` |
| `uefi-runtime-virt.fat` | `4e7d228c6bafa89f152b12c45fc1ef1b1533ef68d09d137abdf4d0610a0c39c9` |
| `qemu/firmware.log` | `cefdb8da53b5eb1e6722a2cd52314101303e7c4cded51b78435be240e228ab77` |
| `console-ramoops-0` | `f61d28bb5e4f3bf283d3f7e1f265b99188ebfc1d4349a79aa4c22e58a99ccb80` |
| `usb.raw` | `d6da30d10e08b2dedfdab2a9d1c83ec2bede97c7823d11896468385bf86d0b9f` |

```umi-evidence
level: L3
claim: Umi CSOT 通过 7.3.10 Runtime RAM 候选完成 EFI ResetSystem 冷重启并返回原系统
result: PASS
date: 2026-12-23
environment: Windows PowerShell、Fastboot 37.0.4、Linux 7.3.10、Project Silicium EFI 2.7
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-linux-73
source_sha: b1552462b6171a05b76e6f32f1622b7468d8dc16
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: generic CSOT，umiLinux DEBUG CLANGPDB AARCH64
toolchain: GCC 13.3.0，GNU binutils 2.42，clang 18.1.3
config: 基线加表中 source.patch，UMI_EFI_RUNTIME_RESET=1，rdinit=/umi-efi umi_efi=ram2 efi=debug tp_printk
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本次会话用户明确授权 Fastboot 验收并确认已进入 Fastboot，随后提供只读回收日志所需的 SSH 登录信息
artifact_sha256: 0a5bf51632e6d44f245639ba92981ee0dbcf4a258b4f17b6ea9a503c7d210c43
commands: fastboot boot Umi-Linux-EFI-73-Runtime.img，capture-usb-console.py usb.raw，python -B verify.py，SSH 只读取得 ramoops 及其 SHA-256
exit: 0
scope: Fastboot 和逐帧校验均返回 0。冷重启据 EFI 入口跟踪点、无 Linux 后备记录以及原系统重新枚举判定。
not_covered: 热复位、关机、MEMRSV 真机样本、经 EFI 启动 fnOS、持久安装、OTA
```
