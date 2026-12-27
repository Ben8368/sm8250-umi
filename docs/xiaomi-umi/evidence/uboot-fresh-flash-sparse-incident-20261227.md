# 全新 U-Boot 镜像刷写的 sparse 零块故障

这是本轮全新 fnOS 1.2.1011 + U-Boot efi-trial 验收的阶段性失败记录，不代表 OTA 验收完成。首次执行完整 `dtbo → boot → userdata → reboot` 后，U-Boot 拒绝自动启动当前 c1193 槽。调查确认触发点是初版 sparse 镜像把全零区段编码为 `DONT_CARE`，Fastboot 跳过这些区段后，userdata 中遗留的字节改变了 c1193 Image 内容。

## 故障与修复状态

| 项目 | 观察或处理 |
| --- | --- |
| 首次刷写 | `dtbo`、`boot` 和 `userdata` 的 Fastboot 写入均返回 `OKAY`，`fastboot reboot` 返回 `OKAY`。 |
| U-Boot 失败 | 当前槽 c1193 的 Image 长度为 47,049,216 字节。U-Boot 实测 SHA-256 为 `0d094eef7c929295bba062a5a47779361ac67c369fa6babcc048290836429d23`，槽清单期望 `e3c4b739f94456c490e819f77d0a3c3991851b60a11e70a6e2a89aee16a7a173`。initramfs 与 DTB 摘要匹配。 |
| 恢复启动 | 仅在 U-Boot 当前会话 RAM 中临时覆盖 `umi_image_sha`，随后 `umi_efi_verify` 和 `umi_efi_start` 启动 c1193。未保存 U-Boot 环境，也未更改槽清单。串口确认 Linux、Btrfs、USB NCM/ACM、`trim_init`、`usersrv` 和 `trim_nginx` 启动。此路径不构成正常哈希验证通过。 |
| 根因修复 | 仓库 `make-sparse-image.sh` 改为调用 `android_sparse_raw.py`。新生成器只写 Android sparse v1.0 RAW chunks，单块最多 64 MiB，并显式写入全零内容。`test_sparse_image.py` 新增 Windows 可运行的零块与 raw round-trip 测试。 |
| 修复镜像 | 当前 `rootfs.img` SHA-256 为 `ab35abdecda6e560add2462539b3e412e6e61217f868b20b2cbab8973818dbbf`。当前 RAW-only `rootfs.simg` SHA-256 为 `fabf77fcbd2be9fa8b632707de8397b43757502c65cc024a0063a7071c5f5f9f`。解析确认 2,661,632 blocks、163 个 RAW chunks、0 个 `DONT_CARE`，展开后摘要匹配 raw。 |
| 验收暂停点 | 首启页面要求接受 fnOS《隐私协议》和《服务条款》。管理员表单已填写但尚未提交，协议项未勾选。已通过异步问题请求本次接受协议的明确授权。未创建管理员、未配置 Wi-Fi、未点击官方 OTA。 |

初版 Fastboot 与 U-Boot 串口记录，以及恢复后 `UMI_BOOTLOG/1` 摘要保存在本机忽略目录 `out/umi-fresh-c1193-20261226/package/`。根目录 `build-manifest.json` 记录了初版 sparse 故障和修复版 converter 身份。初版稀疏镜像 SHA-256 为 `b5ef55a3eb52140a0c3924f245ab3e1119985afbde75323938da57d805003389`。Android sparse v1.0 是有效格式，问题出在零块写入语义，不是 v1.0 版本号。

```umi-evidence
level: L3
claim: 首次全量刷写后 U-Boot 对 fresh c1193 槽拒绝自动启动，UART 哈希比较定位到 Image 字节与槽清单不一致
result: FAIL
date: 2026-12-27
environment: Xiaomi Mi 10 Umi CSOT，fnOS ARM64 UEFI 1.2.1011，U-Boot efi-trial，Windows Fastboot 主机
origin: local
repository: Ben8368/sm8250-umi
branch: codex/wp13-ota-trial
source_sha: d6a89864d4b92cca114c8d1d17831bbf6a43b1a2
linux_sha: NOT APPLICABLE: 使用锁定的 fnOS c1193 内核二进制
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: fresh c1193 rootfs with U-Boot EFI trial
toolchain: Android platform-tools fastboot 37.0.3-16887417
config: 初版 Android sparse v1.0 把全零区段编码成 DONT_CARE；实际 Image SHA-256 0d094eef7c929295bba062a5a47779361ac67c369fa6babcc048290836429d23，期望 e3c4b739f94456c490e819f77d0a3c3991851b60a11e70a6e2a89aee16a7a173；被刷入初版 rootfs.simg SHA-256 b5ef55a3eb52140a0c3924f245ab3e1119985afbde75323938da57d805003389
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮用户授权全量刷写、启动与恢复调试
artifact_sha256: b5ef55a3eb52140a0c3924f245ab3e1119985afbde75323938da57d805003389
commands: fastboot flash dtbo; fastboot flash boot; fastboot flash userdata; fastboot reboot; U-Boot umi_auto; 串口读取 umi_efi_verify 的 SHA-256 拒绝信息
exit: NOT APPLICABLE: 首次自动启动结论来自 U-Boot UART；Fastboot 刷写命令均成功退出
scope: 三个目标分区已按约定顺序写入，用户态因 DONT_CARE 区段留下旧字节，U-Boot Image SHA-256 校验拒绝该槽；RAM 环境覆盖仅用于临时恢复 Linux
not_covered: 修复版全量刷写、无覆盖的正常 c1193 启动、首次管理员完成、Wi-Fi 与真实 WebUI OTA
```

```umi-evidence
level: L1
claim: RAW-only sparse converter 显式写入全零 block 并保持 Android sparse v1.0 展开内容与 raw 一致
result: PASS
date: 2026-12-27
environment: Windows 11 主机，Python 3.14，临时合成 raw 镜像
origin: local
repository: Ben8368/sm8250-umi
branch: codex/wp13-ota-trial
source_sha: d6a89864d4b92cca114c8d1d17831bbf6a43b1a2
linux_sha: NOT APPLICABLE: sparse 转换单元测试，不构建 Linux
profile: Android sparse v1.0 RAW-only conversion
toolchain: Python 3.14
config: distributions/fnos/scripts/android_sparse_raw.py SHA-256 3a924a219a94b75801101497ff58b197264608b44da1b4c72670fdcbe62daf89；测试检查 major/minor 1.0、RAW chunk、零块字节与展开内容
commands: py -3 distributions/fnos/scripts/tests/test_sparse_image.py
exit: 0
scope: converter 单元测试通过；测试脚本中的 Bash wrapper 用例在 Windows 跳过；真实 rootfs sparse 解析确认 163 个 RAW chunks、0 个 DONT_CARE、展开 SHA-256 与 raw 相同
not_covered: Bash wrapper 在 Linux 的集成测试、修复版真机重刷、真实 WebUI OTA
```
