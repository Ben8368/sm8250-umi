# U-Boot c1275 一次性试启动与健康确认

日期：2026-12-26。范围为 Xiaomi Mi 10 Umi（CSOT）、fnOS 1.2.1011、U-Boot `efi-trial` 和官方 fnOS c1275 内核包。

本记录更正[先前 c1275 试验](uboot-ota-c1275-20261226.md)的失败状态，不改写该历史记录。先前试验发现，Linux 对标记为 `no-map` 的 U-Boot 请求页使用 `/dev/mem` 映射会触发 `SIGBUS`/`EFAULT`。本轮新增 `umi-trial-memory.ko`，只允许管理员写入固定保留页，并使用 `memremap()`、缓存持久化及屏障发布请求。该模块进入候选内核的早期加载闭包。

设备端已安装官方 `6.18.18.c1275-trim` image、headers 和 trim 模块包。原始包摘要见[先前记录](uboot-ota-c1275-20261226.md)。本轮通过试验脚本直接排入 release 并调用暂存阶段，模拟 systemd 正在重启的 job 状态，构建 Umi BSP 模块、补丁化官方 Image、生成 initramfs/DTB 与候选槽。候选槽 ID 为 `d6c55e32e2e49ee5018ba0c8368bed2444302c3fd31a3129afe61f1acff012f0`。

请求经 `/dev/umi-trial-request` 写入并回读后，普通暖重启由 U-Boot 消费请求并启动 c1275。实际内核命令行同时包含 `umi.slot` 与 `umi.trial` 的候选摘要，`/sys/firmware/efi` 存在，根文件系统为 Btrfs。`trim_init`、`trim_nginx`、`usersrv`、USB NCM/ACM 与 SSH 均 active，WebUI `/login` 返回 HTTP 200。`umi-ota-confirm.service` 在 18:34:27 开始，并于 18:34:43 成功结束；其后 current 与 confirmed 清单摘要一致，previous 仍指向 c1193，trial 清单已移除。串口启动报告同时列出 120 条 recent kernel warnings，usb/storage/display 三类计数为 0，因此不据此声称内核无警告。

此次更新没有调用 fnOS WebUI/LiveUpdate，也没有执行 `fastboot flash boot`。它验证了官方内核包到 U-Boot 候选槽的构建、一次性暖重启请求、首启健康检查和成功确认。postinst hook 是否由真实 fnOS 更新事务调用、硬件看门狗是否能在候选挂起时复位、断电冷启动及重复 OTA 尚未验证，fnOS 官方 kernel OTA 仍为实验性。

本轮检查了真实更新入口：未认证的 WebUI 检查请求返回 HTTP 401，当前公开更新元数据没有为设备当前分支提供候选（code 1005）。没有可用的登录会话或更新包，因此真实 WebUI/LiveUpdate 事务为 NOT RUN；SSH 凭据未用于 WebUI。

成功确认后另写入一个不匹配任何候选槽摘要的 `UMITRY01` 请求并暖重启。设备再次运行 c1275，cmdline 只有 current 槽标识、没有 `umi.trial`，请求页归零，trial 清单不存在，确认服务因无待确认槽而跳过。该结果验证了无匹配候选的请求会回到 current。

随后构造一个 release 为 c1275、initramfs 仅 104 字节且不含可启动 `/init` 的独立候选，槽 ID 为 `bef9fe8dd0c738942dd6a030b5283f9da2f0aaaaee0855d31bd478ca82b24735`，槽清单 SHA-256 为 `139f38a837955a9ba4c85e1c005c5e6539288c63f392745070a72e93afd0edbd`，initramfs SHA-256 为 `3ee5f4eab03917d91f226aed03b574c5aa60107f7f9a56c90a80032960a5a18`。本工作区未保留该 104 字节 initramfs 现场产物，本轮未重新计算摘要，数值仅作为现场记录保留。重启后设备重新运行原 current c1275，`current.bin` 与 `confirmed.bin` 仍为 `95f24cf4d063c4e0522a7feea961ed529c9a88d80d1a44ccbd602189466be8a`，`previous.bin` 仍为 c1193 的 `400ba0363af853a579d8cd6d78d232b05cd282b2b10c28a616fef21622b727c2`，`trial.bin` 已清除，`rolled-back.bin` 为上述失败候选清单。确认服务运行成功，U-Boot 日志记录 `rolled-back`。这证明未确认候选在后续复位后回到既有 current，且没有提升失败候选。复位原因未捕获，因此不将其归因于硬件看门狗。重启后关键 fnOS 服务均 active，WebUI 登录路径有响应。

为测试 initramfs 阶段挂起，再构造一个带静态 AArch64 `/init` 的候选，该进程进入无限 `pause()`，不会启动 fnOS 用户态或确认服务。候选槽 ID 为 `188dd44828b48308b6593efab5f199e8ab9d1c1a5acb3bdcebdea5a58c00d817`，完整清单 SHA-256 为 `f2210a253580539d01dfe52823987e0e3a711063eecadc9cc8c6e842010c7096`，initramfs 为 600576 字节，SHA-256 为 `55c791be6d5d302bec24b7d8a3a560a4713eaa5ce5e339e5da3e6121431398ff`。本工作区未保留该挂起候选的 initramfs 现场产物，本轮未重新计算摘要，数值仅作为现场记录保留。请求写入并回读一致后重启。设备随后运行原 current c1275，`current.bin` 与 `confirmed.bin` 均为 `95f24cf4d063c4e0522a7feea961ed529c9a88d80d1a44ccbd602189466be8a`，`previous.bin` 仍为 c1193 的 `400ba0363af853a579d8cd6d78d232b05cd282b2b10c28a616fef21622b727c2`，`trial.bin` 不存在，`rolled-back.bin` SHA-256 与候选清单一致，请求页全零。滚回后的 `umi-ota-confirm.service` 正常退出，关键 fnOS 服务 active。此项验证挂起候选没有晋升并在后续启动回到 current。复位原因仍未知，串口日志未覆盖 U-Boot/挂起阶段，pstore 为空，故不声称硬件看门狗触发。设备最终状态保存在忽略目录 `out/wp13-trial/umi-wdt-final-state.txt`，SHA-256 为 `dce4b31609bc98868e59cff790a34f47d0bbde2a6e75693eed01165f52e2eb85`；串口采集 `out/wp13-trial/serial-wdt-hang.log` SHA-256 为 `0397a4f2927318603d88a0877936b24eb2bf816d0dbb77712f4caeadf4d4d4c0`，挂起 initramfs 归档 `out/wp13-trial/umi-wdt-hang-initramfs.cpio` SHA-256 为 `55c791be6d5d302bec24b7d8a3a560a4713eaa5ce5e339e5da3e6121431398ff`。

另在同一设备受控地直接调用已安装的 `/etc/kernel/postinst.d/zz-umi-uboot-slot`，传入当前 c1275 release。钩子成功写入 `requested`，随后直接运行 stage 服务时检测到没有排定 reboot，按设计保留队列且没有创建候选槽。测试清理队列并确认设备继续运行 c1275。此项验证已安装钩子和“不在重启时不暂存”的保护条件；它没有模拟 dpkg 执行内核包 postinst，也没有执行真实 fnOS OTA。记录保存在本地忽略产物 `out/wp13-trial/umi-postinst-stage-guard.txt`，SHA-256 为 `216a2f0c1a0aec39bf6681de5ab459a8844db21f9cefc1348b8bfdf52f6e8dac`。

继续检查设备上已安装的官方 c1275 image 包 postinst，确认其将 `configure`、`abort-upgrade` 等阶段都传给 `/etc/kernel/postinst.d`。在修复前，直接调用该实际 postinst 的 `abort-upgrade` 返回 0，却把当前 c1275 错误写入 `requested`；之后清理了该请求，设备状态未改变。根因是 Umi hook 未检查 `DEB_MAINT_PARAMS`，且队列端允许当前 release 入队。现已限制仅 `configure` 入队，失败阶段只撤销同 release 请求；当前 release 的遗留请求会被清除。设备上的测试先用当前 c1275 配置路径确认不入队，再创建模拟 c1276 请求，通过替换 release 字符串的 c1275 postinst 副本调用 `abort-upgrade`，验证真实 `run-parts` 分发可撤销匹配请求。该回归不是 c1276 官方包安装或 dpkg OTA 事务。设备 `umi_ota_trial.py` 单测 15/15 通过；最终 current/confirmed 为 c1275，previous 为 c1193，无 trial/request，关键服务 active。修复前复现输出保存在 `out/wp13-trial/umi-postinst-abort-repro.txt`，SHA-256 为 `8ef272d3c9d094704827e04cd68d63287fba9002b701093fa11afce467f2e65f`；修复后设备状态输出为 `out/wp13-trial/umi-postinst-fix-device-test.txt`，SHA-256 为 `96297d36ebccb08f2a04429814ab81a97eba872fe043a76e2265d67cdad8b899`；15 项单测输出为 `out/wp13-trial/umi-postinst-fix-unittest.log`，SHA-256 为 `6ecf65dd384cf939f1c2a2599b51952e8bbd3a56d2c9e33fab54c25f59864315`。测试输入包 SHA-256 为 `fbf9300a1137d33c05a07c72ae2f00cf659d82524f3065727a2faa58af702aa5`。

```umi-evidence
level: L3
claim: Umi 上 c1275 官方 fnOS 内核候选经 U-Boot 一次性暖重启启动并通过健康确认
result: PASS
date: 2026-12-26
environment: Xiaomi Mi 10 Umi CSOT，fnOS 1.2.1011，U-Boot EFI efi-trial，Linux 6.18.18.c1275-trim
origin: local
repository: Ben8368/sm8250-umi
branch: codex/wp13-ota-trial
source_sha: d6a89864d4b92cca114c8d1d17831bbf6a43b1a2
linux_sha: NOT APPLICABLE: 已取得的 fnOS 官方 c1275 二进制包未提供可核实的 Linux source commit
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: U-Boot efi-trial，官方 c1275 转换候选
toolchain: 设备 GCC 12.2.0-14+deb12u1、GNU Make 4.3；U-Boot 版本和构建配置见既有 U-Boot 证据
config: /boot/config-6.18.18.c1275-trim SHA-256 8473808037a40fbabcee7c31fe13507971b4c944d86fb4f1bb6fed8bb3932e0d；U-Boot umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 2026-12-26 本轮对话中的用户真机调试、启动和刷写授权
artifact_sha256: 95f24cf4d063c4e0522a7feea961ed529c99a88d80d1a44ccbd602189466be8a
commands: umi_ota_trial.queue/stage（systemctl reboot job 模拟）、无匹配摘要请求写入与两次 systemctl reboot、journalctl、SSH、串口日志、WebUI HTTP 探测
exit: 0
scope: 候选槽 current/confirmed 清单一致；previous 保留 c1193；试启动确认、无匹配请求回退 current、未确认失败候选在后续复位后回到 current；EFI 交接、fnOS 服务和 WebUI 登录路径响应；本轮未写 boot 分区
not_covered: 真实 fnOS WebUI/LiveUpdate 内核事务、postinst 自动触发、复位原因及硬件看门狗因果、断电冷启动、重复 OTA、非空数据与 ACL 恢复
```

```umi-evidence
level: L3
claim: Umi 上未确认的不可启动 U-Boot 内核候选在后续复位后回到既有 current，且未提升候选
result: PASS
date: 2026-12-26
environment: Xiaomi Mi 10 Umi CSOT，fnOS 1.2.1011，U-Boot EFI efi-trial，原 current Linux 6.18.18.c1275-trim
origin: local
repository: Ben8368/sm8250-umi
branch: codex/wp13-ota-trial
source_sha: d6a89864d4b92cca114c8d1d17831bbf6a43b1a2
linux_sha: NOT APPLICABLE: 失败 initramfs 故障注入；运行 current 的 c1275 官方二进制包未提供可核实的 Linux source commit
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: U-Boot efi-trial，c1275 current 与不可启动 initramfs 候选
toolchain: 设备 GCC 12.2.0-14+deb12u1、GNU Make 4.3；U-Boot 版本和构建配置见既有 U-Boot 证据
config: /boot/config-6.18.18.c1275-trim SHA-256 8473808037a40fbabcee7c31fe13507971b4c944d86fb4f1bb6fed8bb3932e0d；U-Boot umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 2026-12-26 本轮对话中的用户真机调试、启动和刷写授权
artifact_sha256: 139f38a837955a9ba4c85e1c005c5e6539288c63f392745070a72e93afd0edbd
commands: 生成无有效 /init 的 104 字节 initramfs 候选并发布试启动请求、systemctl reboot、SSH、journalctl、U-Boot 槽日志和清单摘要核对
exit: 0
scope: 故障候选未被确认；重启后运行 c1275 current；current 与 confirmed 摘要不变，previous 仍为 c1193，trial 清单已清除并生成 rolled-back.bin；关键服务 active；本轮未写 boot 分区
not_covered: 复位原因及硬件看门狗因果、任意挂起状态的恢复时限、断电冷启动、真实 fnOS WebUI/LiveUpdate 事务、重复 OTA、非空数据与 ACL 恢复
```

```umi-evidence
level: L3
claim: Umi 上已安装的 fnOS kernel postinst 钩子可入队 release，stage 在没有 reboot job 时保留队列并拒绝暂存
result: PASS
date: 2026-12-26
environment: Xiaomi Mi 10 Umi CSOT，fnOS 1.2.1011，U-Boot EFI efi-trial，Linux 6.18.18.c1275-trim
origin: local
repository: Ben8368/sm8250-umi
branch: codex/wp13-ota-trial
source_sha: d6a89864d4b92cca114c8d1d17831bbf6a43b1a2
linux_sha: NOT APPLICABLE: 直接调用已安装钩子；设备上的 fnOS c1275 二进制包未提供可核实的 Linux source commit
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: U-Boot efi-trial，当前槽 c1275
toolchain: fnOS Python 3.11、systemd；钩子和试启动脚本由设备本机执行
config: /boot/config-6.18.18.c1275-trim SHA-256 8473808037a40fbabcee7c31fe13507971b4c944d86fb4f1bb6fed8bb3932e0d；U-Boot umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮对话中的用户真机调试与启动授权
artifact_sha256: 216a2f0c1a0aec39bf6681de5ab459a8844db21f9cefc1348b8bfdf52f6e8dac
commands: 直接调用 /etc/kernel/postinst.d/zz-umi-uboot-slot 6.18.18.c1275-trim，再运行 umi_ota_trial.py stage；验证 requested 内容、无 reboot job 分支并清理队列
exit: 0
scope: 已安装 postinst 钩子可记录 release；非重启阶段不暂存候选；测试队列已清理，设备继续运行 c1275；未写 boot 分区
not_covered: dpkg 对内核包真实调用 postinst、官方 WebUI/LiveUpdate 事务、真正新 release 候选、断电冷启动、重复 OTA、非空数据与 ACL 恢复
```

```umi-evidence
level: L3
claim: Umi 上 initramfs PID 1 挂起的未确认候选没有晋升，后续启动回到原 current
result: PASS
date: 2026-12-26
environment: Xiaomi Mi 10 Umi CSOT，fnOS 1.2.1011，U-Boot EFI efi-trial，Linux 6.18.18.c1275-trim
origin: local
repository: Ben8368/sm8250-umi
branch: codex/wp13-ota-trial
source_sha: d6a89864d4b92cca114c8d1d17831bbf6a43b1a2
linux_sha: NOT APPLICABLE: 故障候选复用官方 c1275 Image/DTB，替换 initramfs 为静态挂起 PID 1
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: U-Boot efi-trial，c1275 current 与挂起 initramfs 候选
toolchain: 设备 GCC 12.2.0-14+deb12u1；静态 AArch64 initramfs
config: 原 current 清单 SHA-256 95f24cf4d063c4e0522a7feea961ed529c9a88d80d1a44ccbd602189466be8a；候选槽 ID 188dd44828b48308b6593efab5f199e8ab9d1c1a5acb3bdcebdea5a58c00d817
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 2026-12-26 本轮对话中的用户真机调试、启动和刷写授权
artifact_sha256: f2210a253580539d01dfe52823987e0e3a711063eecadc9cc8c6e842010c7096
commands: 构造 PID 1 无限 pause() 的 initramfs 候选、发布并写入一次性请求、systemctl reboot、核对槽清单与服务、journalctl、串口采集和 pstore
exit: 0
scope: 候选未确认；回到 c1275 current；current/confirmed 清单一致、previous 仍为 c1193、trial 清单不存在、rolled-back 清单匹配候选、请求页全零、关键 fnOS 服务 active；未写 boot 分区
not_covered: 复位原因与硬件看门狗因果、挂起阶段 UART 记录、pstore 复位日志、真实 fnOS WebUI/LiveUpdate 事务、冷启动掉电与重复 OTA
```

本次相关工作区源码以 `source_sha` 为基线，并由以下文件摘要绑定实际工作树内容。

| 文件 | SHA-256 |
| --- | --- |
| `distributions/fnos/scripts/official_c1193_bsp.py` | `e69400abdcd43669f7204a24789d101e44b23ba7f256dfd09b8da2ca6af798ac` |
| `distributions/fnos/scripts/prepare-umi-trial.py` | `98f64c8396e3489b941306faee8c57dde7cb657ef4c65ebc0c3867f508678915` |
| `distributions/fnos/scripts/tests/test_umi_trial.py` | `8d016d13789257abc48ae309fe5e50daa150ba9bce20ab248b5363a235d300cb` |
| `distributions/fnos/scripts/umi_official_compat.py` | `7c1874e181eace0ffa169028ff5d50941498716d18fa64fcf6e2014924b84316` |
| `distributions/fnos/scripts/umi_trial.py` | `88613cc52736a61d7c589d5f1855ba4d80b5edbf58f10296ec6ba7a99f041796` |
| `distributions/fnos/scripts/umi_ota_trial.py` | `3cc2ec3dd55c3df7875580dac59e57e3102a4adc3401f92fab18fc8aea51b223` |
| `devices/xiaomi/umi/kernel/drivers/boot/umi-trial-memory.c` | `383b39e9d34efd1b48ada6b71a69a3bd5928ba2fc064bc167be94ddb31bc7278` |
| `devices/xiaomi/umi/rootfs-overlay/etc/kernel/postinst.d/zz-umi-uboot-slot` | `1a98ff8103081d46eedc57c1d079ae2b619ac7e0be6ce62406e82bebf0f44202` |

主机侧 `test_official_kernel_audit.py` 14 项中 12 项通过，2 项因主机缺少 `dpkg-deb` 跳过；设备 Debian ARM64 Python 3.11 上相同审计套件 14/14 通过。设备 Python 3.11 上的 U-Boot OTA 单元回归 14 项全部通过。`docs_governance.py` 和全仓 `check-repository.py` 均通过，后者使用隔离在忽略目录中的 PyYAML 6.0.3。

```umi-evidence
level: L1
claim: 在 Umi Debian ARM64 Python 3.11 环境完整运行官方内核审计与转换辅助单元测试，包括 dpkg-deb 打包夹具
result: PASS
date: 2026-12-26
environment: Xiaomi Mi 10 Umi fnOS 1.2.1011，Linux ARM64，Python 3.11，dpkg-deb 1.21.22
origin: local
repository: Ben8368/sm8250-umi
branch: codex/wp13-ota-trial
source_sha: d6a89864d4b92cca114c8d1d17831bbf6a43b1a2
linux_sha: NOT APPLICABLE: 主机单元测试，不编译 Linux
profile: official kernel audit unit tests
toolchain: Python 3.11，dpkg-deb 1.21.22
config: test_official_kernel_audit.py 与依赖脚本打包，输入包 SHA-256 f14fb89f4aaa23131908f040b25574f6ba619548053e007c5371b80b96b74319
artifact_sha256: a7282dad25c6197d0b34066f2ca673c8136d0476e161312ec672b9bcfa3fef23
commands: python3 -B -m unittest -v distributions.fnos.scripts.tests.test_official_kernel_audit
exit: 0
scope: 14/14 单元测试通过；覆盖 audit helper、BSP/initrd 转换逻辑、deb 包夹具和 qseecom 镜像补丁函数
not_covered: 真实 fnOS WebUI/LiveUpdate 事务、真实官方内核包安装、指定真机 OTA 启动结果
```

```umi-evidence
level: L3
claim: Umi 上 kernel image postinst 的 abort-upgrade 分发会撤销同 release 请求，正常配置当前 release 不产生试启动请求
result: PASS
date: 2026-12-26
environment: Xiaomi Mi 10 Umi CSOT，fnOS 1.2.1011，Linux 6.18.18.c1275-trim，Python 3.11，dpkg 1.21.22
origin: local
repository: Ben8368/sm8250-umi
branch: codex/wp13-ota-trial
source_sha: d6a89864d4b92cca114c8d1d17831bbf6a43b1a2
linux_sha: NOT APPLICABLE: 设备 c1275 官方二进制包无可核实 source commit；c1276 仅用作队列与 postinst 阶段测试标签
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: U-Boot efi-trial，kernel postinst 阶段过滤与请求撤销
toolchain: fnOS Python 3.11、dpkg 1.21.22、systemd run-parts
config: 测试输入包 SHA-256 fbf9300a1137d33c05a07c72ae2f00cf659d82524f3065727a2faa58af702aa5；修复源码 SHA-256 3cc2ec3dd55c3df7875580dac59e57e3102a4adc3401f92fab18fc8aea51b223；hook SHA-256 1a98ff8103081d46eedc57c1d079ae2b619ac7e0be6ce62406e82bebf0f44202
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 2026-12-26 本轮对话中的用户真机调试与启动授权
artifact_sha256: e85625cbde088a5ca69db7e6db3d3e2112d0cfef7d01409991fb56741de7824c
commands: 复现修复前实际 c1275 postinst abort-upgrade 的错误入队并清理；部署修复；执行当前 release configure hook、模拟 c1276 请求，再以 release 字符串替换后的 c1275 postinst 副本经 run-parts 调用 abort-upgrade；运行 15 项单测并核对 current/confirmed/previous、服务状态
exit: 0
scope: 修复前错误行为有单独输出；修复后当前 release 不入队、abort-upgrade 清除精确匹配请求、current/confirmed/previous 未改变、trial/request 缺失、关键服务 active；单测 15/15 通过
not_covered: c1276 官方包、完整 dpkg 安装事务、fnOS WebUI/LiveUpdate、正常新 release configure 后的实际候选暂存与重启启动
```
