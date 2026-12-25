# c1193 充电、PON、显示和网络候选构建

日期：2026-12-25
范围：Umi CSOT 的 U-Boot efi-slots 与 c1193 候选交叉构建、打包和主机检查。

候选保留于本机 `out/umi-c1193-efi-slots-20261225/`。项目基线为
`f725d2292331bcb14ad45a9adeb06a9dbe998b5d` 加本次工作树改动。
`audit.json` 记录工作树状态、构建脚本和来源锁摘要、本地驱动输入、补丁输出、
每个模块与槽载荷摘要。官方内核源码提交未知，Linux Stable 提交对应外置驱动。

- 13 个外置模块通过 c1193 的 vermagic、OF 别名与导入符号 CRC 校验。PON 模块导入
  `devm_register_reboot_notifier`，Type-C 的 vendor 依赖可在 initramfs 解析。
- 槽包含 47,049,216 字节的官方 Image、69,545,384 字节的 initramfs 和
  532,291 字节的参考 DTB。槽清单摘要为
  `cf9c64f0ab1c235dc0e64997cc4932f0578efff5eb811019d1052c25a90996ad`。
- 网络 overlay 的 keyfile 为 UID/GID 0、模式 0600，等待单元调用
  `nm-online -s -q --timeout=15`。
- U-Boot 在锁定源码上交叉构建，锁定 donor 与 DTBO 校验、DTBO 全表预检和镜像摘要校验通过。
  镜像 SHA-256 为 `582d6262da2a387063a551baccf43a0b33a96ce708a4594f235f7a18220a4bc3`。
- 512 MiB U-Boot sandbox 从 GPT/Btrfs 读入本次 c1193 槽及参考槽。正常读取、EFI 返回、
  缺失清单、载荷损坏、错 UUID 和双槽损坏在内的 15 项场景通过。Sandbox 模拟 EFI 调用和 USB 控制台。

```umi-evidence
level: L2
claim: c1193 外置驱动、EFI 槽、网络 overlay 与配套 U-Boot 镜像完成主机构建和检查
result: PASS
date: 2026-12-25
environment: WSL Ubuntu 24.04 x86_64，AArch64 交叉构建
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-fnos-efi-slots
source_sha: f725d2292331bcb14ad45a9adeb06a9dbe998b5d
linux_sha: 3318f10fa28986dc5767444de585e00369c4ace3
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: experimental-fnos-c1193 / efi-slots / Umi CSOT
toolchain: AArch64 GCC 13.3.0、GNU ld 2.42，实际包版本见本机构建记录
config: 工作树构建，输入摘要见 audit.json；c1193 config SHA-256 04f8d772fba860e08f98b4607d3441885614326a10dfc3b43bd03b6d7e1c09ce；U-Boot config SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
artifact_sha256: 472458b89d0f5b4ef6919666de286376cf4676b6727437a80cb7c9329ac6bc74
commands: build-umi-official.py、build.sh efi-slots、modprobe --show-depends、tar -tvf
exit: 0
scope: audit.json 绑定槽、模块和网络 overlay，U-Boot 构建清单绑定可用于 RAM 验收的镜像
not_covered: 新候选真机启动、充电与保护、PON Fastboot 往返、实际显示、网卡等待、持久启动与 OTA
```
