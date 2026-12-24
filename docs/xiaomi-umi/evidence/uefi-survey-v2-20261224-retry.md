# Umi SMMU v2 启动后的 fnOS 登录与网络状态

2026-12-24，补充[同次启动前三张照片](uefi-survey-v2-20261224-followup.md)及[镜像身份](uefi-survey-v2-20261224.md)。第四张照片显示 OVS 转发单元启动失败、两个依赖作业失败、网络接口单元返回完成，随后 OVS 重新计时。USB ACM 回放与现场跟随记录如下，采用内核单调时间。

| 开机后（秒） | 设备观察 |
| --- | --- |
| 735.73、1035.98 | systemd 对 modprobe 发送 SIGKILL，300 秒后该进程仍在，OVS 转发单元首次进入失败状态。 |
| 1036.13、1336.22 | 第一次自动重试，约 300 秒后启动超时。 |
| 1936.49 至 1942.70 | 第二次进入失败状态，两个 modprobe 仍在。到达 network-online，SSH 监听，tty1 登录服务、usersrv 与 trim_nginx 启动。 |
| 1940.40 至 1986.02 | umiusb0 尝试作为 DHCP 客户端取得地址，报告 ip-config-unavailable，后续重试。 |
| 2026.73、2207.30 | nmbd、containerd 启动失败，随后到达 multi-user 和 graphical 目标。 |
| 2236.72、2326.14 | OVS 第三次启动超时，dnsmasq 仍报 umiusb0 没有地址。 |

主机未取得 USB 租约。未验证 SSH 登录、WebUI、完整服务健康及调查帧 CRC。到达 graphical 目标不能证明图形桌面或网页可用。

核对本次内核包的配置与模块依赖，QRTR、ath11k PCI、Open vSwitch 都是模块，ath11k PCI 没有声明对 QRTR 的直接依赖。Linux 7.3.10 的 kmod.c 在异步任务同步请求加载模块时发出警告，模块初始化可能等待异步任务完成。该机制与图 1 的堆栈吻合。缺少滞留进程的内核栈，不能认定 OVS 超时的唯一原因。下轮临时启动提前加载 QRTR，核对协议族注册顺序、警告、udev、OVS、USB 地址和启动耗时。

| 本地留存 | SHA-256 |
| --- | --- |
| 第四张原图 | `224cdd096afb63b1c12156a82739a81fdd840812187936f03bb8f8255f782c7e` |
| ACM 回放及跟随至 10:31:05（UTC+8） | `cf3fd4e8a1b3bda4aaf439d07a5d278bf172a0dfbd1801ed5fd15bd6a6d5d7d5` |
