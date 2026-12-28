# Umi Recovery 临时启动试验

日期：2026-12-28

范围：Xiaomi Mi 10 Umi CSOT 的 Fastboot RAM 启动、U-Boot 菜单和 Recovery 探针观察。

用户授权先进行真机试验。两次均使用 `fastboot boot`，未执行 flash、erase 或分区写入。

| 项目 | 结果 | 现场观察 |
| --- | --- | --- |
| Linux Recovery 探针 | FAIL | Fastboot 返回 0，用户观察到黑屏或停在启动画面。Windows 未收到预期 USB ACM 数据，无法确认内核或 init 已运行。用户按键恢复 Fastboot。 |
| U-Boot 菜单 | PASS | Fastboot 返回 0，用户看到菜单。 |
| 菜单选择 Recovery | FAIL | 用户报告选择后返回或报错。固件串口未采集，具体失败点未知。 |

Linux 探针 SHA-256 为 `3e1ff8eb610f45b31392c04197da21941d6be7d5c67358aadc8af0335bb65013`。
探针使用构建记录中的内核、DTB 和 Recovery init，额外叠加测试用 USB ACM 输出。
它由 ABL 直接启动，未经过 U-Boot。U-Boot 镜像 SHA-256 为
`1ee0e716cd630c039b3e40dfcca7f919fab59169cc8df55436c6fa7b3d7468eb`，
对应[本地构建记录](umi-recovery-build-20261228.md)。

独立 Recovery 分区没有预置本次载荷。未取得错误码，不能将菜单返回归因于特定检查。
本轮没有验证 EFI 交接、ISO 安装、系统分区写入或断电恢复。原始 Fastboot 输出位于本地
`out/recovery-build-20261228/`，串口采集文件没有有效数据。源码工作树身份见构建记录。
