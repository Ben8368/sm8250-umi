# Umi 原生 fnOS USB 地址冲突修复

2026-12-26（主机 UTC+08:00），复查[上次 RAM 验收](official-c1193-bsp-ram-20261225.md)
后原生系统的 USB 故障。复用[原生 Boot](uboot-efi-slots-20261225.md)（SHA-256
`d1df9fe38df72d520b716525a20fa5a0c715740a6c53b7535ee133894853f6b2`），
仅在 RAM 镜像内修改 initramfs，临时通过串口报告网络状态。未刷写分区。

启动 35.90 秒时，`umiusb0` 和 `umiusb0-ovs` 同时持有 `172.16.42.1/24`。
设备向 `172.16.42.2` 回包走物理口。备份现有物理口配置后移除重复地址，
确认路由改走 OVS，再将项目的 `umi-usb-setup` 连接的 IPv4 方法保存为 `disabled`。
45.15 秒时，仅 OVS 持有地址，路由经 OVS，修复退出码为 0。

修复后和再次进入原生系统后，主机分别 ping 四次均收到四次应答，SSH 返回 OpenSSH 标识，
登录页均返回 HTTP 200（4853 字节）。第二次 Windows 最初为链路本地地址，手动对 USB 网卡
执行 DHCP 续租后取得 `172.16.42.2`。SSH 免密认证未通过，未验证账户登录。
本机记录在 `out/umi-usb-fix-20261226/`，含修复镜像、构造脚本和两次串口日志。

后续 c1193 更新包保留根卷的连接配置。主机回归覆盖物理口 disabled、auto 和 manual
三种配置的解包保留行为。旧归档仍含静态连接文件，不能将其直接覆盖到已启用 OVS 的根卷。

```umi-evidence
level: L3
claim: 原生 7.3.10 下修复物理口与 OVS 地址重复后，USB 主机可达 SSH 和登录页
result: PASS
date: 2026-12-26
environment: Windows USB NCM/ACM、fnOS Btrfs、原生 7.3.10-csot-sm8250
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-fnos-efi-slots
source_sha: f725d2292331bcb14ad45a9adeb06a9dbe998b5d
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
profile: Umi CSOT 原生 Boot 临时 initramfs 网络修复
toolchain: Python 3.14.2、Fastboot 37.0.4-17106620、Windows curl 和 ping
config: 工作树基线加本机临时 diagnose.sh，SHA-256 cd4928c947e0c8952378b8137ae521c044152dfdad1a8d144469a7829ab4fee6
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮用户要求修复网络并将设备切入 Fastboot
artifact_sha256: 495c97f6f4072c691a8d84d129697d95d04eefb74f81d6abc645d3ba0b7e681c
commands: fastboot boot、串口读取、ip route get、nmcli connection modify、ping、SSH 标识与 HTTP 探测
exit: 0
scope: RAM 修复脚本和网络探测通过，原生系统重新启动后复查 USB 连通性
not_covered: SSH 认证、完全自动续租、c1193 再启动、旧模块和槽清单恢复、OTA
```
