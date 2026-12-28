# 技术债台账

只记录有意保留的工程妥协。偿还后移入带日期的[归档](archive/README.md)并保留 ID。未证实的假设见 [RISK_REGISTER](RISK_REGISTER.md)。

| ID | 位置与妥协 | 原因 | 责任 | 偿还条件 |
| --- | --- | --- | --- | --- |
| TD-001 | 三篇混合文档和历史证据保留本地盘符归档路径与本机用户目录路径 | 不改写历史证据，保留原链接 | 维护者 | 建立证据归档索引后以稳定标识替换，并处理 R-009 |
| TD-002 | 内部标识保留旧名称：恢复协议 `FNNAS-UMI-RECOVERY/1`、USB 产品名、打包 Maintainer、EDK2 诊断文本、`source-lock.json` 说明 | 改标识会改变协议、产物或来源锁，不属于文档任务 | 维护者 | 独立功能变更中同步协议版本与测试 |
| TD-003 | `boot/loaders/edk2/README.md` 同时承载构建指南与 2026-12-04 的历史证据 | 保留既有链接与证据完整性 | 维护者 | 证据迁入 archive 并在原处留链接 |
| TD-004 | `docs/` 根下的存储、验收与已知问题文档未迁入 `docs/xiaomi-umi/` | 避免断链 | 维护者 | 全仓链接检查通过后统一迁移 |
| TD-005 | 受行数门禁的源码单文件黄灯（下表） | 行数仅作 Python/构建工具等受门禁源码的维护信号；C/C++ 与设备树不按行数登记 | 各子系统维护者 | 对应受门禁文件降至 300 行及以下后移除记录 |
| TD-006 | [Umi CSOT 暂存](../devices/xiaomi/umi/kernel/scripts/stage.py)仍用 Python 脚本在构建时改写、注入上游源码 | 便于快速迭代，但上游漂移会扩大维护与审查成本 | 内核维护者 | 完成 [WP-08](implementation-plan.md#wp-08-迁移边界)，移除已迁移的动态源码改写 |
| TD-007 | Modem EFS 持久化写入失败的资源收尾，以及 TFTP 空闲会话超时和回复编码中的两处有符号比较诊断 | 源码对照确定两处均在拆分前存在。本轮仅建立回归基线 | Modem 维护者 | 独立验证写入失败的 fd 与临时文件收尾，并验证 TFTP 空闲会话超时策略、消除现有编译诊断 |

## 源码行数黄灯（TD-005）

| 源码 | 责任 | 跟进条件 |
| --- | --- | --- |
| `boot/loaders/edk2/prepare-linux-profile.py` | 引导维护者 | 有 EFI 交接夹具时分离配置与 DTB 生成 |
| `devices/xiaomi/umi/boot/abl/tools/rebuild-boot.py` | 引导维护者 | 镜像格式扩展时提取布局校验，回归打包字节 |
| `distributions/fnos/scripts/native-rootfs.py` | fnOS 维护者 | 补镜像验证夹具后分离制备与产物审计 |
| `distributions/fnos/scripts/tests/test_native_rootfs.py` | fnOS 维护者 | 继续扩展服务策略覆盖时拆分 RootFS staging 与服务策略夹具 |
| `distributions/fnos/scripts/tests/test_native_usb.py` | Umi 维护者 | 继续扩展 USB 网络覆盖时拆分接口生命周期与 DHCP 策略测试 |
| `distributions/fnos/scripts/tests/test_official_kernel_audit.py` | fnOS 维护者 | 后续扩展审计覆盖时拆分包夹具与转换兼容性测试 |
| `distributions/fnos/scripts/tests/test_umi_trial.py` | fnOS 维护者 | 后续扩展时拆分槽位恢复与 postinst 夹具 |
| `distributions/fnos/scripts/umi-ota.py` | fnOS 维护者 | OTA 策略变更时拆分检查与执行，并保持安装入口 |
| `distributions/fnos/scripts/umi_official_compat.py` | fnOS 维护者 | 兼容处理扩展时拆分 Image、固件和 initramfs 策略 |
| `distributions/fnos/scripts/umi_ota_trial.py` | fnOS 维护者 | OTA 试启动稳定后拆分队列、暂存与确认路径 |
| `tools/build/kernel-release.py` | 发布维护者 | 有发布服务替身时分离证据审核与托管操作 |
| `tools/verify/docs_governance.py` | 工具维护者 | 下次扩展规则前分离文档结构与事实检查 |
| `tools/verify/tests/test_docs_governance.py` | 工具维护者 | 下次扩展夹具时按规则类别拆分测试 |
| `tools/source/stage_fnos_userland.py` | fnOS 维护者 | 下次扩展下载流程时分离候选 ISO 与锁定归档暂存 |
