# 全清重刷后的 c1193 首启记录

日期：2026-12-27

范围：Fastboot 清除 `userdata` 与 sda35、写入 c1193 镜像、重启和首启串口摘要。管理员初始化、Wi-Fi、WebUI 建卷与本轮 OTA 未验。

日期为 2026-12-27。对象为 Xiaomi Mi 10 Umi CSOT。本记录只覆盖 Fastboot 擦除、镜像写入、重启及串口首启摘要，不代表管理员初始化、Wi-Fi、fnOS 建卷或本轮 WebUI OTA 已验收。

## Fastboot 写入

本机授权的全清流程依次执行 `fastboot erase primary`、`fastboot erase userdata`、`fastboot flash dtbo`、`fastboot flash boot`、`fastboot flash userdata` 和 `fastboot reboot`。每条命令退出码均为 0。`primary` 对应本机此前采集到的 sda35 用户存储分区。`userdata` 擦除后写入 10,902,046,656 字节 Android sparse 镜像，内含 c1193 初始内核槽。

Fastboot 在各次 flash 前输出 `fetch:super ... unknown command`，但目标分区的 `Writing ... OKAY` 和命令退出码均成功。`userdata` erase 还输出了 F2FS format 提示，随后 erase 返回 `OKAY`，并完成 fnOS Btrfs 镜像写入和启动。

镜像清单记录的输入为 fnOS 1.2.1011 ARM64 UEFI ISO 用户态，rootfs sparse SHA-256 为 `fabf77fcbd2be9fa8b632707de8397b43757502c65cc024a0063a7071c5f5f9f`，`dtbo.img` SHA-256 为 `ddeb27e95d213d4739178447b8bc33668add42988cef554de9f2b5da8dbddefd`，U-Boot `boot.img` SHA-256 为 `2dae0df585f78ee7782b95cc285b83e6b4764c0884f7b7d44cb2c4112844466a`。镜像清单标明初始槽数量为 1、版本为 `6.18.18.c1193-trim`，未预装 c1275。

原始 Fastboot 输出保存在 `out/umi-fresh-c1193-20261226/package/flash-clean-c1193-20261227.log`。首启 ACM 采集保存在 `out/umi-fresh-c1193-20261226/package/firstboot-usb-serial-20261227.log`。

## 首启观察

串口连续报告 `kernel=6.18.18.c1193-trim`、`rootfs=btrfs`、USB NCM/ACM 服务 active，并报告 `setup_ipv4=172.16.42.1/24`。首启过渡期间 `trim_init`、`trim_nginx` 和 `usersrv` 从 inactive/activating 转为 active。随后稳定摘要多次报告 `recent_kernel_warnings=120 usb=0 storage=0 display=0`。这只是启动摘要，不能替代完整 system journal 和内核日志，也不能独立证明 mdadm udev worker 与 `systemd-udev-settle` 状态。

WebUI 当前停在首启管理员表单。设备名 `umi` 和管理员名 `xiaoluo` 已填，密码栏与协议同意项仍待用户在页面完成。SSH 尚未开放，尚未取得该启动的完整 journal。设备有 Wi-Fi 连接所需的 SSID 和密码，但本轮尚未设置或验证无线连接。

## 验收状态与限制

本轮全清擦除、指定镜像写入和 c1193 首启已观察成功。完整验收结果仍为 **NOT RUN**。待管理员初始化后，需采集完整日志、检查 c1193 单槽清单和 Wi-Fi，使用 WebUI 创建存储空间并做写入读回及重启持久性检查，之后再由 fnOS WebUI 更新到 c1275并验证 U-Boot 槽位切换、确认和回退。

本机仓库 `HEAD` 为 `d6a89864d4b92cca114c8d1d17831bbf6a43b1a2`，工作区含未提交修改。镜像清单没有记录完整工作树摘要，所以本记录不把该提交号冒充为镜像的完整源码身份，也不作为发行或全功能 L3 验收结论。
