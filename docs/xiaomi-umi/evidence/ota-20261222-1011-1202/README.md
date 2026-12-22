# Umi OTA 实测（2026-12-22）

日期：2026-12-22

范围：单台 CSOT 的 fnOS 更新、启动保护、数据文件和硬件功能复测。

小米 10 CSOT，fnOS 1.2.1011 → 1.2.1202。用户授权通过飞牛 Web 更新并自动重启。镜像运行 `7.3.10-csot-sm8250`，内核源码 `ea5adf2e9e933a41805de530979d773340ee0cc0`，内核包 SHA-256 `cd8556b50c1a929ba9ebbfaacccf2fe8cd6fbd2cb6de0def2c5163634ca4de50`。该次实测不构成其他版本或设备的支持承诺。

## 结果

- 更新后 Boot ID 改变，运行内核保持不变。Boot、DTBO、GPT、根文件系统 UUID、分区 UUID、受保护文件及运行内核模块和固件均通过前后比较，`dpkg --audit` 无输出。Boot 完整备份已在设备外核对摘要。
- 数据卷内临时 1 MiB 文件重启后 SHA-256 一致，验证后已清理。未验证普通用户 ACL、回收站和恢复。
- 升级前后 NFSv4.2 本地只读挂载及文件比较通过。测试结束后移除临时导出。厂商更新关闭共享协议，未开启用户未配置的共享。
- Turnip Adreno 650 的 Vulkan 缩放处理通过。`vulkaninfo --summary` 枚举失败。Iris V4L2 H.264 编解码通过 16 帧，影视服务日志识别 V4L2 和 GPU。直接 libva 初始化及配置档枚举成功，厂商 FFmpeg 的 VA-API H.264、HEVC 编解码和缩放失败，实际影视客户端播放和转码仍待验证。
- `resmon_service`、`dsmgr` 和 Docker 重启后均运行，Docker 服务端返回 28.5.2。蓝牙初始化失败日志本次未出现。WebDAV 在启动准备期间被停止，留下 `failed (signal)`，确认服务已禁用后清除了失败状态。
- NFS 测试前的启动日志出现 `nfsdcld` 管道关闭告警。先停止客户端跟踪进程，再关闭内核 NFS 服务，重复只读挂载与卸载后未出现管道告警，两个服务均正常停止。修复已安装到测试设备并加入镜像构建配置，仍需新镜像冷启动复验。
- 启动镜像未对齐、GPU 等供电使用 dummy regulator、PCIe IOMMU 格式提示和 initramfs 缺少 `fsck.btrfs` 的日志仍存在。本次 GPU 与 Btrfs 实测通过，固件交接和电源配置需单独验证。

## 耗时

按上一启动的 journal 单调时钟计算，从更新器启动到关机约 24 分 46 秒。重启后的启动与服务恢复另计。

| 阶段 | 时间 |
| --- | --- |
| `preupdate` | 19 分 26 秒 |
| 官方内核包 | 2 分 12 秒 |
| `trim` 用户态包 | 1 分 48 秒 |
| 其余包、后置脚本和关机 | 约 1 分 20 秒 |

预更新脚本先移除旧 Docker 包，再通过 APT 下载指定版本和依赖。观测到 HTTPS 连接持续传输，约 12 分钟时累计接收 64 MB。随后脚本运行 `grub-mkconfig`，探测多个分区。更新器另行下载官方包。网络和分区探测占用主要等待时间，未证明可以安全并行运行这些包事务。

后续可在维护窗口先用受信任的 APT 源预下载相同版本的 Docker 依赖，核对缓存命中和剩余空间。厂商更新器自行下载的包需单独验证是否支持缓存。保留包管理锁、签名校验和厂商重启流程。每次记录各阶段单调时钟、下载字节和分区探测耗时。

## 证据与限制

原始 journal、快照、比较结果和 Boot 备份保存在本地忽略目录 `out/private-acceptance-39b9733/`，含设备信息，分发前需脱敏。快照比较覆盖保留内核的状态，未核对厂商 OTA 包签名原件。修正后的 `umi-ota.py` 在已屏蔽的服务上验证持久 `/dev/null` 链接，避免 systemd 对 drop-in 的重载提示造成误报。

| 文件 | SHA-256 |
| --- | --- |
| `before-ota-final.json` | `c4690383a521ea087ce3d50ccff2d9537fb3a944a956bbdf09ed5fb55d48eb4d` |
| `after-ota.log` | `bc0d57adc8f3744c9d927ad0256fcce47d4b7823584443051657ec508eda9c64` |
| `ota-compare.json` | `059aac67f2153f1bd278e157b996d02c2076d9e7217fceeabd2a980a1160e393` |
| `post-full-journal.log` | `5a838c0e9b25f5bc208a92af61a95cb530b4a59f9d648657e16f5bf7faa8d686` |
