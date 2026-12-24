# Umi SMMU v2 同次启动的网络服务等待

2026-12-24。此记录补充[当次临时启动](uefi-survey-v2-20261224.md)的屏幕与 USB ACM 观察，复用该记录的镜像和构建身份。用户提供三张照片，随后重新连接 ACM，回放本次 journal。时间均为 Linux 开机后的秒数。

| 时间 | 观察 |
| --- | --- |
| 14.65 至 15.37 秒 | 图 1 对应 ath11k PCI 异步探测。QMI 创建套接字时触发 __request_module 警告，随后记录 PF_QIPCRTR 协议族注册。 |
| 133.23 秒 | systemd-udev-settle 等待队列清空超时，后续服务继续启动。 |
| 135.28 至 435.47 秒 | 图 2 与图 3 显示 ovs-vswitchd 启动作业计时。串口记录启动约 300 秒后 systemd 报告启动超时并尝试终止服务。 |

期间 dnsmasq 多次报告 umiusb0 缺少地址。计时更新与定时任务日志表明当时用户态仍能调度。上述先后顺序不能证明 Wi-Fi 警告导致 OVS 超时，也不能据此判定 SMMU 调查结果。前次 [fnOS RAM 启动](uefi-power-fnos-20261223.md)也记录过 udev 和 OVS 异常。

本地留存三张原图及回放，未分发原始日志。回放 SHA-256 为 `466af6bb7c2f67ee7b09e412706c72c8290bece05f893b642d22a5c19cf848a7`。
