# RootFS 文件层

`./tools/build/image.sh overlay ROOTFS_STAGING` 将 [Umi 板级文件](../devices/xiaomi/umi/rootfs-overlay)复制到暂存根目录。fnOS 独立处理用户态、服务和镜像布局。

现有 Umi 文件由原生 fnOS 组装选用。新增覆盖前逐项确认登录、SSH、
网络和 systemd 与官方 donor 的兼容性，再安装到目标镜像。

原生镜像可用 `UMI_FFMPEG_ARCHIVE=/path/to/ffmpeg-source.tar.gz` 离线构建独立的
ARM64 `ffmpeg` 和 `ffprobe`。归档必须通过 [FFmpeg 来源锁](architecture/source-locks.md#reviewed-archive-lock-format)
校验；构建时零 fuzz 应用 Venus H.264 补丁、显式启用 V4L2 M2M，并检查静态链接。
工具安装在 `/usr/local/libexec/umi-ffmpeg/`，不替换底包的二进制或共享库，
也不给 `mediasrv` 设置 `LD_PRELOAD`。镜像与外部校验表均记录源码、补丁和工具摘要。
构建依赖 ARM64 交叉 GCC、binutils、静态 libc 开发文件和 GNU Make。

旧 `UMI_MEDIASRV_FFMPEG_ARCHIVE` 参数会报错，而不是静默安装无效 preload。
锁定来源 `n9.1` 对应 `libavcodec.so.63`，当前 1253 底包的原生媒体服务依赖 `.61`；
历史真机 `.62` shim 不适用于两者。独立工具的探针不等于 fnOS 影视服务已采用 9.1，
不替代 HLS、浏览器播放及 Venus 真机验收。
