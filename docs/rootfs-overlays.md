# RootFS 文件层

`./tools/build/image.sh overlay ROOTFS_STAGING` 将 [Umi 板级文件](../devices/xiaomi/umi/rootfs-overlay)复制到暂存根目录。fnOS 独立处理用户态、服务和镜像布局。

现有 Umi 文件由原生 fnOS 组装选用。新增覆盖前逐项确认登录、SSH、
网络和 systemd 与官方 donor 的兼容性，再安装到目标镜像。

影视转码修复不是通用静态 overlay：原生 `native` 镜像构建可通过
`UMI_MEDIASRV_FFMPEG_ARCHIVE=/path/to/ffmpeg-source.tar.gz` 选择性集成。构建脚本
只接受与[来源锁](architecture/source-locks.md#reviewed-archive-lock-format)的 SHA-256 匹配的 FFmpeg 归档，交叉编译
`mediasrv-venus.so` 到 `/usr/local/lib/umi-media-venus/`，并写入
`mediasrv.service.d/90-umi-venus-h264.conf`。该 drop-in 只影响媒体服务，兼容库
编译时要求 `libavcodec` 62.28 的头文件（FFmpeg 8.1），仅对 donor 的
`62.28.101` 运行库执行修复；其他版本保持原行为。升级来源锁前须核对结构体布局，
不能用导出符号版本或交叉编译成功代替 ABI 核查。未设置该环境变量
时镜像不带库，也不启用 drop-in。输出镜像会记录库 SHA-256 与构建日志。

构建主机需提供 `aarch64-linux-gnu-gcc` / `objdump` 交叉工具链。完成后应先做
镜像只读审计，再在设备上分别验证服务启动、HLS/网页播放及软件回退路径；
目前完整长片、拖动和 360p 回归未通过前，不应把镜像称为完整验收版。
