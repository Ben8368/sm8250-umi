# 实施计划

工作包只写依赖与完成条件；当前优先级由 [CONTEXT](CONTEXT.md) 选择。涉及真机的包都需要明确授权和匹配的原厂 DTBO 预检。

| 工作包 | 内容 | 依赖 | 完成条件 |
| --- | --- | --- | --- |
| WP-01 | 6.18.67 `csot-90` 真机内核验收 | 授权；Actions 产物（30 天保留）或同源本地构建 | L3 记录绑定源码 SHA、Linux SHA、包 SHA-256；关闭 R-001 |
| WP-02 | WebDAV/FTP TLS 真机端到端验收 | WP-01 的新镜像 | WebDAV、FTPS 访问记录；关闭 R-002 |
| WP-03 | 从最终 DTB 与镜像核实 GPU OPP、热管理、电量上限默认值 | 无（仅主机） | 结果写入能力表；关闭 R-004、R-005 |
| WP-04 | UEFI：保留区核对，再测 Linux EFI Stub 与 `ExitBootServices()` | 授权 | 分阶段记录；关闭 R-003 |
| WP-05 | 新镜像的 fnOS 用户态与 OTA 验收 | WP-01 | 分别记录，不互相代替 |
| WP-06 | 首个本仓库 Release | WP-01、WP-05；本地提升工具 | 标签、源码与真机证据齐备；更新 README 事实标记 |
| WP-07 | 修正 `platforms/qualcomm/sm8250/kernel/source.sh` 中补丁清单消息的 `$selected` 未展开 | 无 | 独立 PR，附清单输出测试 |
