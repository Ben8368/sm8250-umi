# Umi Recovery 7.3.10 RAM 启动

日期：2026-12-28

范围：Xiaomi Mi 10 Umi CSOT 的 ABL 直接 RAM 启动和只读诊断菜单。

用户授权本轮真机试验。使用 `fastboot boot` 临时启动，退出码为 0。
串口报告 `kernel=7.3.10-csot-sm8250 root=ram`。选择菜单 1 后收到
块设备列表，包括 `sda34` 的 134217728 个 512 字节扇区。随后发送菜单 2 请求重启。
本轮未执行刷写、擦除或 GPT 修改。重启后的 fnOS 健康状态未独立采集。

探针 SHA-256 为 `96c86b4b038de243e4fb97035ef4e84bb4cfce5e3f60387779715141ecf16324`。
使用本地已有的 7.3.10 Boot 镜像，SHA-256 为
`73f0aac4c1104cfbe3c28b9eeecd7c6d8b9e52ea0bc00c05bd6e80cd7df0d570`。
其构建记录标注 Linux 提交 `ea5adf2e9e933a41805de530979d773340ee0cc0`，项目提交
`8a3ea6f234711237b28c70b566f9a80c6a602482`，并包含本地 NFS 与 initramfs 适配。
探针额外叠加 USB ACM 输出，使用修正了挂载目录创建的 Recovery init。

本地串口日志 `ram-probe-serial.log` 的 SHA-256 为
`18c03e0c72f6490fb63b450fb8b5a2e554aaec3e3cced6364cc9e6aaaa7e231d`，
菜单响应日志 `ram-probe-menu.log` 为
`f6bd9588f4eb6277d20c2adf4ea0ce234c9cac52f04123907a89776dc1170d9a`。
原始日志保存在 `out/recovery-build-v2-20261228/`。

本次未经过 U-Boot EFI 交接，未部署独立 Recovery 分区，也未验证 ISO 安装或
GPT 双副本。此前菜单选择返回的结果见[临时启动试验](umi-recovery-ram-20261228.md)。
