# Umi Boot 对照与外层 DTB 复核

2026-12-25，用户授权临时启动。8 MiB FAT 对照沿用上一轮候选的固件，
加入 `UmiLinuxBoot.efi`，用于观察 EFI 应用入口。`fastboot boot` 返回 0，
Windows USB 枚举监视在观察期间持续报告 Fastboot，未采集到 ACM 输出。
没有屏幕记录，固件执行位置未知。未刷写或擦除分区。

随后在同一 Fastboot 会话尝试原生派生 Boot，命令返回 1，提示
`Failed to load/authenticate boot image: Load Error`。这次未重新进入
bootloader，不能作为独立的原生启动对照。原生镜像的内核和 DTB 与来源一致，
除根 UUID、initramfs 与其关联的长度和镜像 ID 外，未发现封装差异。错误原因未知。

外层 DTB 复核发现，上一轮使用的上游静态 DTB 缺少该 DTBO 第 11 项引用的
153 个符号。项目原生 Boot 的 DTB 可通过 libfdt 应用该项，忽略停用的
`abl_ovf` 和符号元数据后，树内容无差异。此结果为主机检查，尚未证明是上轮失败原因。
新的封装从已校验的原生 Boot 提取外层 DTB，固件及 RAM FAT 保持不变。
新版候选尚未上机。8 MiB 对照已尝试启动，尚无证据证明 EFI 应用执行。

| 文件 | SHA-256 |
| --- | --- |
| 8 MiB 对照 | `60a605fe5d6f3b42bcffab9d59d6c1bfc1d492035ab1c321aced694dc209f126` |
| 对照 Fastboot 日志 | `7c5258196ed963b0cd4ceb97093a8df9812a9f8bad891a1b2fa6436f78bfe241` |
| 原生派生 Boot | `fa48abfefd4825764b286e89959d161abafcbc9af84b8f90372e5df86186b34a` |
| 原生对照 Fastboot 日志 | `f8028bfa09bc08246537c12cbabfaddfafaf3e55df364ecd7208b3d960ea9c73` |
| 新版候选 | `3b41467c9a0cc5e1320726591dcd1faf7a1043532028cd419fe337e20871987a` |
| 新版外层 DTB | `beeede2131d52dfd2f6085c7a93f3d33203e2423ed1aee52d8205bcedf32c308` |

```umi-evidence
level: L3
claim: 8 MiB RAM FAT 对照在 Umi 上进入 EFI 应用
result: UNKNOWN
date: 2026-12-25
environment: Windows Fastboot、USB ACM 和 Windows USB 枚举监视
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-boot-embedded-efi
source_sha: 1d711df8f5a5a1285ba472a7a75589cb7aaa9620
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB，8 MiB RAM FAT 对照
toolchain: Debian 12，clang 14、LLD 14、Python 3.11
config: 固件沿用上一轮候选，外层仍使用上游静态 DTB
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 用户授权上机测试并确认 Fastboot
artifact_sha256: 60a605fe5d6f3b42bcffab9d59d6c1bfc1d492035ab1c321aced694dc209f126
commands: fastboot boot control-8m.img；USB 枚举监视；USB ACM 采集
exit: 0
scope: Fastboot 命令返回 0，未取得可证明 EFI 应用执行的输出
not_covered: 屏幕状态、固件执行位置、fnOS 启动、持久安装与 OTA
```
