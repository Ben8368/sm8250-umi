# RootFS 文件层

`./tools/build/image.sh overlay ROOTFS_STAGING` 将 [Umi 板级文件](../devices/xiaomi/umi/rootfs-overlay)复制到暂存根目录。fnOS 独立处理用户态、服务和镜像布局。

现有 Umi 文件由原生 fnOS 组装选用。新增覆盖前逐项确认登录、SSH、
网络和 systemd 与锁定 ISO 用户态的实际行为，再安装到目标镜像。

原生镜像默认从 [FFmpeg 来源锁](architecture/source-locks.md#reviewed-archive-lock-format)
构建 ARM64 `ffmpeg` 和 `ffprobe`，安装至 `/usr/local/libexec/umi-ffmpeg/`。
工具启用 VA-API 并链接目标 libva，保留 V4L2 Venus 补丁。构建与镜像校验记录
源码、补丁和工具摘要。ISO 内的 mediasrv 及其共享库保持原样。

离线构建设置 `UMI_FFMPEG_ARCHIVE` 指向已校验的源码归档。构建依赖见
[构建指南](xiaomi-umi/build.md#qualcomm-va-api)。独立工具测试不代表 fnOS
影视服务已使用该版本。

## 原生 Btrfs 子卷

原生镜像仍以顶层 ID 5 为根。打包时预建 `/var/lib/machines` 和
`/var/lib/portables` 两个空的 `root:root`、`0700` 子卷。启动日志证明，
systemd 252 即使遇到已存在的子卷，仍会按 ISO 用户态中的 `Q` 规则执行配额
ioctl，并因 `O_PATH` 描述符报 `EBADF`（systemd #25468）。因此镜像在
`/etc/tmpfiles.d/` 为这两个同名配置生成高优先级副本，只将对应 `Q` 规则改为
普通目录 `d` 规则，并保留同一文件内的其他规则。子卷布局由镜像构建预置，
不启用配额、不改写 `/usr/lib/tmpfiles.d/` 中的 ISO 原件，也不引入系统快照
或 OTA 子卷布局。成品验证检查两个子卷、默认 ID 和配置副本。
