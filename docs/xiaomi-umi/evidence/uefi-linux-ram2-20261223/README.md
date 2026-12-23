# RAM2 外层 FAT 与 Linux initramfs 隔离

2026-12-23。范围为主机编译、镜像预检和 QEMU virt 对照。未在 Umi 上启动 RAM2。

2026-12-23 补充说明。上段限定本篇主机记录的范围。同日另行执行的 [Umi CSOT 真机启动](device.md)记录了独立 initramfs、探针 PID 1 和 USB ACM 回报。

[RAM1 真机](../uefi-linux-ram1-20261223/device.md)已通过 EFI 启动内核，但把 80 MiB 外层 FAT 当作 initramfs。RAM2 在完成原始树审计之后，复制 EFI 配置表中的 FDT，移除 /chosen 下的 linux,initrd-start 和 linux,initrd-end。手机入口要求两项都存在、长度合法且范围为 80 MiB。原始树仍供固件使用。如果子应用返回，启动器尝试恢复原配置表。Linux 仍由 LoadFile2 接收单独归档。加入 efi=noruntime 以隔离此前的重启异常，固件运行时服务仍需单独修复。

本地 out/uefi-efi2 保留第一次复制尚未完成时触发的子模块检查失败。复制完成后重新构建到 build-r2。source.patch SHA-256 为 `b65b9b88d185485543e328347b30b5ba6dc5829c4590eee89fe3e3970c1e2e87`，已在基线上应用并用实包 DTB 复跑保留区测试。沿用 [RAM1 输入](../uefi-linux-ram1-20261223/README.md)的 v4 包装器、stage.fat、内核和 DTBO。新编译的 FD 未替换包装器中的实测 FD。

| 产物 | SHA-256 |
| --- | --- |
| UmiLinuxBoot.efi | cf4f0d2a6ca372a30e0a63886bd6db5495f1859c55ca8ec925b1b12104968dea |
| VirtLinuxBoot.efi | a256ae601d80834f6b7a0022dd85a27a17ef30e6457c88ce4df3edd8d67a06b7 |
| INITRD.GZ | 7142ca0a7a67e0072f5075d828d56d604aeac76744b8ef1e31716a26f8222632 |
| virt.fat | f422006da1abe68beb51bab272df65dfc2298d325a2e782aace120c7968d8a76 |

## 对照

使用 [采集脚本](../../../../boot/loaders/edk2/capture-linux-efi-qemu.py) 的 --fat --outer 模式，virt 的 /chosen 指向 [0x50000000, 0x55000000)，同时将对应 FAT 装入该段 RAM。每次均从只读 virtio-blk 启动。RAM1 对照的串口确认交付 12513900 字节，随后画面显示 /umi-efi 缺失和 VFS panic。RAM2 的串口确认移除外层属性并交付 12514016 字节，画面显示执行 /umi-efi 和 EFI_RAM2 pid=1 cmdline=yes sysfs=yes chosen=yes outer=no。虚拟机无 Umi UDC 或背光。

- RAM1 control/frame-09.ppm SHA-256 为 2152d33759641c65dc6b9514b0446f4895be73fff39f7034db71165f2b4d0a87。
- RAM2 graphics/frame-18.ppm SHA-256 为 e459f05d18df79d90d8601b38041e6c28789ffef58bab59f5c8bf29aef009674。

```umi-evidence
level: L2
claim: RAM2 编译、Umi 镜像回读与 DTBO 11 预检通过，QEMU virt 在外层 FAT 冲突条件下执行 /umi-efi
result: PASS
date: 2026-12-23
environment: WSL2 Ubuntu 24.04 x86_64, QEMU virt 8.2.2 cortex-a57 1024 MiB ramfb acpi=off，QEMU_EFI.fd SHA-256 d2d1228a664adbaed2148c2661e30c930af9bf09f03b6d5aa2a8bbc9cb5cab43
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-reservation-audit
source_sha: 5b59f27a537774ce2322610b96a40d2d80f878aa
linux_sha: 4700e3adf3b24b39dd4929e9c6d62811ba3ccea8
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64，归档 CSOT90 6.18.65
toolchain: clang 18.1.3, Python 3.12.3, mtools 4.0.43, dosfstools 4.2, dtc 1.7.0
config: 上述 source.patch，build-r2/overlay-manifest.json SHA-256 10de273f24e83dbcb979eb833ad95d6130f85534cc4cc33c64615b48b33e93d9
artifact_sha256: d21043f2828c7cde022b64a080523c15ecc30c90795b9aca9847bf95a1481371
commands: build-linux-ram-experiment.sh, package-linux-efi.py --umi 和 --virt 分别打包并 --verify-only，check-installed-dtbo.py dtbo.img 11 wrapper.dtb --protect-live，capture-linux-efi-qemu.py --fat --outer，sha256sum -c SHA256SUMS 和画面核对
exit: 0
scope: 产物摘要对应 Umi-Linux-EFI-RAM2.img，仅离线回读。QEMU 使用表中 virt.fat，独立验证启动到探针 PID 1
not_covered: RAM2 手机启动、最终 EFI 内存图、复位服务修复、fnOS 经 EFI 启动及 OTA
```
