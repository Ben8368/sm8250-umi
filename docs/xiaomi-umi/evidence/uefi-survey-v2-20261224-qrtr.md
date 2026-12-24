# Umi CSOT 只读 SMMU 调查与 QRTR 预加载复测

2026-12-24 10:41:25（UTC+8），用户再次进入 Fastboot 并要求继续临时验证。使用[前次镜像](uefi-survey-v2-20261224.md)的原生 boot 输入和根卷，以[临时诊断工具](../../../boot/loaders/edk2/README.md#temporary-fnos-relay-without-ssh)加入调查回传和 QRTR 预加载。仅临时启动，未刷写分区。fnOS 正常挂载已有根卷并运行。

## 固件与内核

Project Silicium EFI 2.7 交接至 Linux 7.3.10-csot-sm8250，9.65 秒挂载 sda34 的 Btrfs。10.11 至 10.25 秒记录 8 行本次调查。USB ACM、SSH 获取的内核日志与 systemd 归档的原始 console-ramoops-0 三者解析一致。两份副本 CRC32 都是 9A4E95EC。旧归档在本轮 initramfs 中报告 unavailable，前次调查仍未核验。

```text
CR0=00270406 ID0=4C017E57 ID1=6000004A groups=87 active=1
slot=4 SMR=84020820 S2CR=00000004 UFS=0
```

在 DXE 可见的非安全全局表中，唯一有效条目未匹配 SID 0xE0 或 0x4E0。slot 是流匹配条目编号。调查不能证明任何上下文库归属。本轮关闭 UFS 接管，[此前路由失败](uefi-ufs-device-20261223.md)仍需[平台 DMA 资源依据](uefi-ufs-qcom-20261223.md)。

## fnOS

与[上次等待](uefi-survey-v2-20261224-retry.md)相比，QRTR 在 10.27 秒注册，早于 14.76 秒的 QCA6390 探测，未观察到上次的 kmod 警告。udev settle 在 15.11 秒完成，OVS 在 17.48 秒启动且未重试。一次复测支持加载次序假设，尚未取得前次阻塞线程栈。当前仍有 qcom-pon 重名堆栈和 EFI RTC 读取失败。

31.53 秒 OVS 内部接口报告 172.16.42.1/24，主机取得 172.16.42.2。Web 首页返回 HTTP 200（4853 字节），SSH 使用已有主机密钥记录验证并登录。多用户目标耗时 77.18 秒，systemd 报告启动耗时 77.193 秒。SSH 复核 nmbd、containerd、Docker 与 trim_nginx 均为 active。唯一失败单元 NetworkManager-wait-online 在 76.80 秒超时。底层 umiusb0 使用自动 IPv4 且无限重试，umiusb0-ovs 已连接。USB 网络服务重试 1 次。后续工作树的 modprobe 软依赖和 USB 脚本调整未部署到这台手机。

## 本地证据

| 物料 | SHA-256 |
| --- | --- |
| 原生内核包 | `cd8556b50c1a929ba9ebbfaacccf2fe8cd6fbd2cb6de0def2c5163634ca4de50` |
| 临时探针脚本 | `3f31eb383fc7b539f9e973bb98ff77e387e895bba8235824d3acd9ec063d0372` |
| 中间镜像 | `ca6a928592fb983f1ce59d28e3aa0a6e64b26bea26a52fe9a818ae99e5631a4b` |
| 固件覆盖清单 | `6a41f4f42bfaaddbe96406b2a1a67c79e149f7a5c6c024cec3ec989ccb890196` |
| 固件 FD | `653ea16d5a228e50d8a7f67d67c956d752d278bf51232ca5f746fe7edd290b83` |
| 原始 ramoops | `3ed5ba5a7e0ef27645844d13cadf4ae02eb6fcf5c0e3c44a1300f2492dbb5ff1` |
| USB ACM | `c12df6d76c032b42ec4bbd7209fd94ad20de57712fe4d1e30d4f7c83c23c6cbf` |
| SSH 状态 | `d1245ce9cfb4fc358b0640c7451b2164db7a754dde832bee1667de128db589fe` |

```umi-evidence
level: L3
claim: QRTR 预加载后经 UEFI 临时启动 fnOS，两份 SMMU 调查帧 CRC 通过，USB 管理链路可用
result: PASS
date: 2026-12-24
environment: Windows Fastboot、USB ACM 与 NCM、SSH、Project Silicium EFI 2.7
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-ufs-review
source_sha: e4d41068e61b8ba09547cc0ba9bdd98f7d469faf
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64、csot 原生 fnOS RAM
toolchain: clang 18.1.3、GCC 13.3.0、GNU ld 2.42
config: 工作树见上表覆盖清单与中间镜像，运行时复位与只读调查开启，UFS 接管关闭
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 用户确认已进入 Fastboot 并要求继续临时验证，提供 SSH 账户
artifact_sha256: bb901c86c4ccadbf23f96ca0d647aa2c8cd009759fcbd53ae52746fae7765fda
commands: fastboot boot、verify-umi-smmu-survey.py --relay current 与原始归档 --require-crc、SSH 及 HTTP 查询
exit: 0
scope: 本次 EFI 交接、调查帧 CRC、OVS 启动、USB 地址、SSH 登录及首页响应
not_covered: 完整服务健康、WebUI 功能、OTA、物理 UFS DXE、ESP、GRUB、持久安装和新根镜像冷启动
```
