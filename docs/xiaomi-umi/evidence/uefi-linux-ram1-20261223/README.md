# UEFI RAM1 的 Linux EFI 交接

日期为 2026-12-23。范围为主机构建、离线检查和 QEMU virt 从 FAT 启动至 PID 1。未用本包启动 Umi。

2026-12-23 补充说明。上段限定本篇主机记录的范围。同日另行执行的 [Umi CSOT 真机启动](device.md)记录了内核接管、initramfs 解包失败和后续 panic。

## 输入与构建

源代码基线见下。包含本轮和此前未提交 v4 改动的本地 out/uefi-efi1/source.patch SHA-256 为 `742b10ffaa2ac87165f1068521180e38755fdc6aae1b8e5968a4112f9c4a5db8`。补丁只含引导工具和设备覆盖层，已在独立基线上应用并复跑保留区测试。编译清单、工具版本和打包日志在同目录 build、versions.txt、pip.txt 和 pack-*.log。

沿用 [v4 已测包装器](../uefi-fastrpc-v4-20261223/README.md)的压缩 BootShim、FD 和 CSOT DTB。新编译的 FD 未装入候选。80 MiB FAT16 放在 Android v2 ramdisk 段，头部声明的范围为 [0x01000000, 0x06000000)，单独 DTB 改到 0x06100000。ABL 的实际放置由运行时 FDT 确定，需在手机上核对。

| 输入或产物 | SHA-256 |
| --- | --- |
| v4 包装器 | b1f8e87a220edf8fadd022c57068c439653f041f42ef551517dc136ac462c288 |
| 实包 CSOT DTB | ebce30e2eb15bb777602c41bc25a44ecc455b34b6453cb582e4b69c18d7ad2f4 |
| 预检 DTBO | 70840bc4ecc8b76158d746610ccbe812ee425fa27d5abf1b13d623a7949461f6 |
| 归档 stage.fat | 641f7dc5458f2720067f5477537ef774c704e635a588828a8171af5fea73eb11 |
| 原 LINUX.EFI | 9b7fee5c5c08ab1b0b7a65cff7a107869f5fd78af74ed8a0218af49c1a95cd76 |
| 原 INITRD.GZ | 3c2b829ff46b7e3a572e466faaa35e966281d59a6dba1f4d60150de6e054f78a |
| 追加 /umi-efi 的 INITRD.GZ | 187b484298e8e2be382db072e710740ed6dbf3897330149a136fdbb1ce57a05b |
| UmiLinuxBoot.efi | f1b90755387a5da07a2fb1d44e9f121fff630fa8617df243dfea122d2cf50daa |
| VirtLinuxBoot.efi | 76a24f1f82d81886a5ec7a9ffce23f211c80c90b4983c2211fdad6feca103b26 |

```umi-evidence
level: L2
claim: 编译两种 AArch64 EFI 应用并生成 Umi-Linux-EFI-RAM1.img，回读和离线 DTBO 索引 11 预检通过
result: PASS
date: 2026-12-23
environment: WSL2 Ubuntu 24.04 x86_64
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-reservation-audit
source_sha: 5b59f27a537774ce2322610b96a40d2d80f878aa
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
linux_sha: 4700e3adf3b24b39dd4929e9c6d62811ba3ccea8
profile: umiLinux DEBUG CLANGPDB AARCH64, 归档 CSOT90 6.18.65 内核
toolchain: clang 18.1.3, Python 3.12.3, mtools 4.0.43, dosfstools 4.2, dtc 1.7.0
config: 上述 source.patch，overlay-manifest.json SHA-256 5814dd4699f33074c117f55023db2207b2f7b8cb5b48503387482286c6be244d
artifact_sha256: 67a124b99b626c46e97eff6dfcacf24076331c91bd213c7689fbf62ea07f6946
commands: build-linux-ram-experiment.sh, package-ram-experiment.py --verify-only, package-linux-efi.py 分别使用 --umi 和 --virt 生成并加 --verify-only 回读，check-installed-dtbo.py dtbo.img 11 wrapper.dtb --protect-live
exit: 0
scope: 构建、Android 头和段、FAT 文件回读、实包 DTB 离线叠加。主机另复跑 test-fdt-reservations.py、test-relay-board.py 和 test-fdt-replay.py
not_covered: 重编内核、手机加载位置、Umi 上的内核交接、最终内存图和实际动态分配
```

## QEMU virt

使用[采集工具](../../../../boot/loaders/edk2/capture-linux-efi-qemu.py)的 --fat 模式，只接只读 virtio-blk 磁盘。由 QEMU 固件选择 EFI/BOOT/BOOTAA64.EFI 和 virt FDT。未传 -kernel、-initrd 或 -append。检查 graphics/firmware.log 和 frame-25.ppm，串口记录到 StartImage 和 LoadFile2 交付 12513900 字节。画面显示释放 initrd、执行 /umi-efi、6.18.65-csot90-sm8250 及 `EFI_RAM1 pid=1 cmdline=yes sysfs=yes chosen=yes`。chosen 仅检查 EFI 系统表、内存图起点和大小属性非空。虚拟机没有手机 UDC 和 CSOT 背光，ACM 和背光探测失败。

负例使用 Umi 包内的 FAT 直接挂到 virt，观察到 `refused non-Umi RAM path`。用三字节覆盖虚拟盘副本的 INITRD.GZ，回读拒绝，应用报告 `Compromised Data`，没有执行 StartImage。把 VirtLinuxBoot.efi 更名为手机应用后打包也被拒绝。无显示的串口采样按 15 或 18 秒超时终止，退出码 124，日志仅用于核对分支。下列退出码对应独立的 ramfb 完整采集及摘要复核。

```umi-evidence
level: L2
claim: QEMU virt 从只读 FAT 通过共享启动代码向 EFI Stub 提供独立 initramfs，运行到 /umi-efi PID 1
result: PASS
date: 2026-12-23
environment: WSL2 Ubuntu 24.04, QEMU 8.2.2 virt acpi=off cortex-a57 1024 MiB ramfb, QEMU_EFI.fd SHA-256 d2d1228a664adbaed2148c2661e30c930af9bf09f03b6d5aa2a8bbc9cb5cab43
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-reservation-audit
source_sha: 5b59f27a537774ce2322610b96a40d2d80f878aa
linux_sha: 4700e3adf3b24b39dd4929e9c6d62811ba3ccea8
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: VirtLinuxBoot.efi, Ubuntu EFI 2024.02-2ubuntu0.10
toolchain: clang 18.1.3, Python 3.12.3, QEMU 8.2.2
config: 上述 source.patch 和 virt 应用。固件源码 SHA 对应应用构建，虚拟机使用 Ubuntu QEMU_EFI.fd
artifact_sha256: 337f0b023d61fbc093f9b79ff6e9a41efe388a4c026bdf018ff64ceeed19520b
commands: python3 -B capture-linux-efi-qemu.py --fat virt.fat QEMU_EFI.fd graphics, sha256sum -c SHA256SUMS, 人工检查串口与截图
exit: 0
scope: FAT 到 PID 1。frame-25.ppm SHA-256 494be89deb57c431be661eac56a9888edbfb89a420ab73e85eb8d52873bd5552
not_covered: Umi FD、RAM FAT 驱动和设备入口正例、ExitBootServices 返回值、最终内存图、fastrpc、fnOS 与 OTA
```
