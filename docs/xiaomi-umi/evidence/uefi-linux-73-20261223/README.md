# RAM2 通用 7.3.y 内核与最终 EFI 内存图探针

2026-12-23。本地范围为编译、镜像回读、归档 DTBO 预检和 QEMU virt 启动。

Linux Stable `auto` 解析为 7.3.10。构建用同一版本与剥离后的提交离线重放。Umi 候选沿用 [v4 recorder](../uefi-fastrpc-v4-20261223/README.md) 的 BootShim、FD 与 CSOT DTB。新启动器、内核和独立 initramfs 装入 RAM FAT。启动参数使用 `efi=debug,noruntime`。

| 产物 | SHA-256 |
| --- | --- |
| `Image` | `c986861c5b7f31f1902b210e9669547d9e38fe3b5bac1884bb9c397f320b982d` |
| `Umi-Linux-EFI-73.img` | `0bf38b46ecdfa8a9f9d0453fc9f4bb0a0ddc169cd5d943ad253cb61a949d0472` |
| `uefi-73-virt.fat` | `aa36bac2705c2738ac1194722a4393f974216c2e9283de4f677f4d4b655a9505` |

本地归档 `out/uefi-linux-73-r2/` 保存构建与打包日志、输入摘要、工作区基线及补丁。`source.patch` 的 SHA-256 为 `78e99048c6671f762bd0182a16c2382600b87353dad6e535c1b409fa8d753ee5`，其中内核构建子集 `kernel-project.patch` 的 SHA-256 为 `88cded85ba8ed1c00e9b403962eeaeb5554aa5f08a7d46c8643952a9063027eb`。首轮启动到 PID 1 后，来宾重启关闭 QMP，截图采集器以 BrokenPipeError 退出。归档保留首轮日志和截图。修复后的 `qemu-capture.patch` SHA-256 为 `a7a71c9adf2505e017f1c7cfb9d54ac9e003420e7ae125b4f030257b987a4cc3`。

`qemu-final/firmware.log` 记录外层 FAT 边界移除、LoadFile2 交付 1008522 字节、EFI Stub 退出 Boot Services，随后执行 `/umi-efi` PID 1，`cmdline=yes sysfs=yes chosen=yes outer=no`。最终内存图为 `0x690` 字节，描述符长度为 `0x30`，串口有 35 条描述符。采集进程退出码为 0，`SHA256SUMS` 全部通过。`frame-17.ppm` 可见 PID 1 与标志，其 SHA-256 为 `739cb50c29ced4e2018b2f9f10c5bb09d9f68e75e98cd06a391485fffdf8163d`。

```umi-evidence
level: L2
claim: generic 7.3.10 内核和 EFI 启动器编译通过，Umi 候选回读和归档 DTBO index 11 预检通过，QEMU virt 启动到探针 PID 1 并输出最终 EFI 内存图
result: PASS
date: 2026-12-23
environment: WSL2 Ubuntu 24.04 x86_64，QEMU virt 8.2.2 cortex-a57 1024 MiB ramfb acpi=off，QEMU_EFI.fd SHA-256 d2d1228a664adbaed2148c2661e30c930af9bf09f03b6d5aa2a8bbc9cb5cab43
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-linux-73
source_sha: b1552462b6171a05b76e6f32f1622b7468d8dc16
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: generic CSOT 90 Hz，umiLinux DEBUG CLANGPDB AARCH64
toolchain: GCC 13.3.0，GNU binutils 2.42，pahole 1.25，clang 18.1.3，Python 3.12.3，dtc 1.7.0
config: 基线加上述未提交工作区补丁，最终内核 .config SHA-256 0870e437fcd94057b5d85351034b93aa90fa006aac93716e878342f2f38fd485，overlay-manifest.json SHA-256 0e7d6a84a700bac94c113423274cbe83990adccfb2de8f051ffd06627daaaa75
artifact_sha256: 0bf38b46ecdfa8a9f9d0453fc9f4bb0a0ddc169cd5d943ad253cb61a949d0472
commands: ci-build.sh generic，build-linux-ram-experiment.sh，package-linux-efi.py --virt/--umi 和 --verify-only，check-installed-dtbo.py index 11 --protect-live，capture-linux-efi-qemu.py --fat --outer，sha256sum -c SHA256SUMS
exit: 0
scope: 摘要对应 Umi RAM 候选。启动验证使用上表的 virt FAT 和 QEMU 固件，含 80 MiB 外层 FAT 冲突对照
not_covered: 本候选的 ABL、Umi UDC、CSOT 显示、真机最终保留区、EFI 运行时复位、fnOS 启动和 OTA
```
