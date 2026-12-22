# 2026-12-22 Umi CSOT 的 VA-API 与 WebDAV 观察

日期：2026-12-22

范围：`7671ed1` 镜像的独立媒体工具测试，以及同一内核指纹下对 WebDAV 的运行时复验。以下记录不覆盖后续提交。

## VA-API H.264 解码

```umi-evidence
level: L3
claim: 独立 FFmpeg 9.1 与 Qualcomm VA-API 1.2.0 对 1080p H.264 无 B 帧合成流的解码帧摘要匹配软件参考
result: PASS
date: 2026-12-22
environment: fnOS 1.2.1011 ARM64，Linux 7.3.10-csot-sm8250
origin: local
repository: Ben8368/sm8250-umi
branch: codex/ffmpeg-vaapi-default
source_sha: 7671ed1b1169aa73ce0bc6316464df40daf33d78
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
profile: csot
toolchain: GCC 13.3.0、GNU ld 2.42、GNU Make 4.3、DTC 1.7.0、pahole 1.25
config: fnOS 1.2.1011 trimfs.tgz SHA-256 a4b69d44356f024bb60bbc951f65ba7999f81bf329ee1c0c25ed6626dfdc8390；csot 内核包 SHA-256 cd8556b50c1a929ba9ebbfaacccf2fe8cd6fbd2cb6de0def2c5163634ca4de50
device: Xiaomi 10 (Umi)
variant: CSOT 面板
authorization: PR 29 的镜像刷写与媒体真机测试会话
artifact_sha256: e91b8ad4c149f4b1352cd9270886eea7488f8a629b3d7884ca1b1337ca368eb2
commands: 厂商 FFmpeg 用 testsrc2 与 libx264 生成合成流；独立 FFmpeg 分别用软件解码及 -hwaccel vaapi 生成 framemd5，再逐帧比较
exit: 0
scope: 120 帧，CPU/GPU 拷贝与线程数 1/4 共四组；素材生成、软件参考与四组硬解进程均退出 0，四组各 120 帧摘要一致
not_covered: 真实媒体库、fnOS 应用调用、HEVC Main10、OTA 与其他硬件变体
```

同轮测试中，短 H.264 无 B 帧流在 360p、720p、1080p 的八组测试均匹配软件参考。H.264 含 B 帧和 HEVC 解码出现同步超时。H.264 / HEVC 编码控制返回错误，VA-API 缩放打开 Vulkan 设备失败。

## WebDAV 运行时复验

```umi-evidence
level: L3
claim: 为直接安装到运行中系统的 WebDAV 临时适配绑定可复现的完整源码和产物身份
result: UNKNOWN
date: 2026-12-22
environment: Xiaomi 10 Umi CSOT，Linux 7.3.10-csot-sm8250，fnOS WebUI 与 SSH
origin: local
repository: Ben8368/sm8250-umi
source_sha: UNKNOWN
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
artifact_sha256: UNKNOWN
commands: WebUI 关闭并单击开启；systemd-analyze verify、systemctl show、ss、journalctl、curl 匿名 HTTPS PROPFIND
exit: NOT APPLICABLE: WebUI 操作与多条诊断命令无单一退出码；systemd-analyze verify 退出 0，最终 PROPFIND 返回 401
scope: 运行时安装 drop-in、readiness unit 和传输辅助程序后，单击开启成功；WebDAV active/running、无重启，HTTP 关闭、HTTPS 5006 监听；用设备证书验证 TLS 连接
not_covered: 运行时适配文件与提交的完整字节对应关系、新镜像冷启动、RPC 提供方异常退出后的恢复、认证文件操作、通用客户端信任与 FTPS
```
