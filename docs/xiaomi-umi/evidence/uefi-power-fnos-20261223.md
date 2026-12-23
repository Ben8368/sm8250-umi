# Umi EFI 关机与原生 fnOS RAM 启动

日期 2026-12-23。两次均使用 Fastboot 临时启动，未写入分区。源码基线为
`7f8f3de050136705e6d53b1b27156b12b6117769`，构建时有本地修改。
固件使用锁定的 `48bc41218c480519bfd299c22205f44e418df9d0`。
原始日志、构建清单与源码补丁保留在本机 `out` 归档。

## EFI 关机

USB ACM 收到探针与内存图，21 个固定区及 7 个运行时 MMIO 页通过检查。
约 37 秒处的 ramoops 连续记录如下。

```text
EFI_SHUTDOWN requesting power off
umi_efi_power_off: (efi_power_off+0x0/0x48)
umi_efi_reset_type: (virt_efi_reset_system+0x0/0x128) type=2
umi_efi_reset: (virt_efi_reset_system+0x0/0x128)
```

校验器退出 0，归档中无 PSCI 回退记录。用户观察到关机息屏，USB 持续供电后
设备再次启动。未测量电源轨或断电后的保持状态。两次读取 journal 的 `FILE` 字段
得到相同的 76,253 字节。

| 物料 | SHA-256 |
| --- | --- |
| 关机 RAM 镜像 | `a57188d73ba62b160f1a93d90fcbd98028748b0e8aaa04ad424b23a68ceb96c5` |
| 关机 ramoops | `14fea692178aded5265dc94e29fa75a27fbf2fd61d1c50d9cb526b7930a610fa` |
| 构建 overlay 清单 | `b26478a272bf743b125d77bcd7fb741791ca862d3e13ab033b250d3499a302aa` |
| 构建源码补丁 | `cf72d5af66b0911dc60a350c185736842d98c03c4003eb6ef8af660ad711174b` |

```umi-evidence
level: L3
claim: Umi CSOT 的 EFI 运行时关机进入类型 2，用户观察到关机息屏
result: PASS
date: 2026-12-23
environment: Windows Fastboot、USB ACM、SSH、Linux 7.3.10、Project Silicium EFI 2.7
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-shutdown-validation
source_sha: 7f8f3de050136705e6d53b1b27156b12b6117769
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: generic CSOT，umiLinux DEBUG CLANGPDB AARCH64
toolchain: GCC 13.3.0、GNU binutils 2.42、clang 18.1.3
config: 基线加上表构建源码补丁，UMI_EFI_RUNTIME_RESET=1，UMI_EFI_RUNTIME_SHUTDOWN=1
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 用户要求验证 EFI 关机并在 Fastboot 与电源状态变化时现场协助
artifact_sha256: a57188d73ba62b160f1a93d90fcbd98028748b0e8aaa04ad424b23a68ceb96c5
commands: fastboot boot、verify-memory.py、verify-runtime-shutdown.py
exit: 0
scope: Fastboot、内存图与关机跟踪校验退出 0，物理息屏由用户观察
not_covered: 电源轨测量、无 USB 供电的关机保持、持久安装
```

## 经 EFI 启动原生 fnOS

使用本地原生启动镜像的内核与原始 initramfs。镜像根 UUID 与当时运行系统的
根卷一致，内核构建 ID 与运行系统一致。EFI 日志显示 Project Silicium EFI 2.7，
随后执行 `/init` 并挂载 Btrfs 根卷，进入 fnOS 的 systemd。用户照片与 USB
日志均显示服务启动。启动较慢，`systemd-udev-settle` 失败，`ovs-vswitchd`
启动超时，USB 网络未稳定取得地址。未验证完整 WebUI 或所有服务健康。

| 物料 | SHA-256 |
| --- | --- |
| fnOS RAM 镜像 | `5b323541641d733fdb31e34bfa42519454f8cfb296d37d1037448167e6e3301b` |
| 原生 Boot 输入 | `d1df9fe38df72d520b716525a20fa5a0c715740a6c53b7535ee133894853f6b2` |
| USB 原始记录 | `857925a1d549f32f3fd065b8fd031a28bc8d2d87d928163c202d583f70030aca` |
| 构建 overlay 清单 | `8f6ad5478f1b28989e5f61691632fed2a732f2a01b943df888c0a7fc2a8a4323` |
| 本地实现快照 | `3c4366a39b7337ae6fe5f1d27aa9906ce6acc0b0b4c1d76e504c132eb46a76ba` |

```umi-evidence
level: L3
claim: Umi CSOT 经 EFI 加载原生 fnOS 内核与 initramfs，挂载根卷并进入 systemd
result: PASS
date: 2026-12-23
environment: Windows Fastboot、USB ACM、Linux 7.3.10、fnOS ARM64、Project Silicium EFI 2.7
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-shutdown-validation
source_sha: 7f8f3de050136705e6d53b1b27156b12b6117769
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: csot 原生 fnOS Boot，umiLinux DEBUG CLANGPDB AARCH64
toolchain: GCC 13.3.0、GNU ld 2.42、clang 18.1.3
config: 上表本地实现快照，原生 Boot 输入与 overlay 清单摘要均见上表
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 用户要求经 EFI 启动 fnOS 并提供 SSH 只读访问
artifact_sha256: 5b323541641d733fdb31e34bfa42519454f8cfb296d37d1037448167e6e3301b
commands: fastboot boot，USB 当前启动日志采集，用户屏幕观察
exit: 0
scope: Fastboot 返回 0，内核记录 EFI、运行 /init、挂载根卷并进入 systemd
not_covered: 完整服务健康、OTA、持久安装；USB 网络地址和部分服务启动有异常
```
