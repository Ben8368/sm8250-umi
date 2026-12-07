# 技术债台账

只记录有意保留的工程妥协。偿还后移入带日期的[归档](archive/README.md)并保留 ID。未证实的假设见 [RISK_REGISTER](RISK_REGISTER.md)。

| ID | 位置与妥协 | 原因 | 责任 | 偿还条件 |
| --- | --- | --- | --- | --- |
| TD-001 | 三篇混合文档和历史证据保留本地盘符归档路径与本机用户目录路径 | 不改写历史证据，保留原链接 | 维护者 | 建立证据归档索引后以稳定标识替换，并处理 R-009 |
| TD-002 | 内部标识保留旧名称：恢复协议 `FNNAS-UMI-RECOVERY/1`、USB 产品名、打包 Maintainer、EDK2 诊断文本、`source-lock.json` 说明 | 改标识会改变协议、产物或来源锁，不属于文档任务 | 维护者 | 独立功能变更中同步协议版本与测试 |
| TD-003 | `boot/loaders/edk2/README.md` 同时承载构建指南与 2026-12-04 的历史证据 | 保留既有链接与证据完整性 | 维护者 | 证据迁入 archive 并在原处留链接 |
| TD-004 | `docs/` 根下的存储、验收与已知问题文档未迁入 `docs/xiaomi-umi/` | 避免断链 | 维护者 | 全仓链接检查通过后统一迁移 |
| TD-005 | 源码单文件行数黄灯（下表） | 已按职责解除红灯；剩余拆分需在对应回归条件下进行 | 各子系统维护者 | 单文件降至 300 行及以下后移除对应记录 |
| TD-006 | [Umi CSOT 暂存](../devices/xiaomi/umi/kernel/csot/stage.py)仍用 Python 脚本在构建时改写、注入上游源码 | 便于快速迭代，但上游漂移会扩大维护与审查成本 | 内核维护者 | 完成 [WP-08](implementation-plan.md#wp-08-迁移边界)，移除已迁移的动态源码改写 |

## 源码行数黄灯（TD-005）

| 源码 | 责任 | 跟进条件 |
| --- | --- | --- |
| `boot/loaders/edk2/prepare-linux-profile.py` | 引导维护者 | 有 EFI 交接夹具时分离配置与 DTB 生成 |
| `devices/xiaomi/umi/boot/abl/tools/rebuild-boot.py` | 引导维护者 | 镜像格式扩展时提取布局校验，回归打包字节 |
| `devices/xiaomi/umi/boot/edk2/overlay/LinuxFdtDiag/LinuxFdtDiag.c` | 引导维护者 | 下次诊断扩展前分离 FDT 检查与 EFI 入口，回归 QEMU |
| `devices/xiaomi/umi/kernel/csot/mhi_sahara_cdev.c` | 内核维护者 | 通道更新时分离传输与字符设备生命周期 |
| `devices/xiaomi/umi/kernel/dts/sm8250-xiaomi-umi-common.dtsi` | 内核维护者 | 下次板级描述调整时分离音频与资源，比较 DTB |
| `devices/xiaomi/umi/userspace/ffmpeg/mediasrv-venus.c` | 媒体维护者 | 媒体接口更新时分离探测与参数适配 |
| `devices/xiaomi/umi/userspace/modem/mi10-mdm-sahara.c` | 基带维护者 | 增补离线夹具后分离镜像传输与 EFS 会话 |
| `devices/xiaomi/umi/userspace/modem/mi10-mdm.c` | 基带维护者 | 在启动流程更新时分离 esoc 与 MHI 编排 |
| `devices/xiaomi/umi/userspace/modem/mi10-qmi-data.c` | 基带维护者 | 数据会话调整时独立回归配置、连接与监测 |
| `devices/xiaomi/umi/userspace/modem/mi10-qmi.c` | 基带维护者 | 诊断更新时将状态解码移出 CLI |
| `devices/xiaomi/umi/userspace/modem/tqftpserv/tftp-packet.c` | 基带维护者 | 补报文夹具后分离编码与选项解析 |
| `devices/xiaomi/umi/userspace/modem/tqftpserv/tftp-request.c` | 基带维护者 | 有读写请求夹具后分离初始化策略 |
| `distributions/fnos/scripts/base_image.py` | fnOS 维护者 | 镜像审计变更时分离布局识别与内容盘点 |
| `distributions/fnos/scripts/native-rootfs.py` | fnOS 维护者 | 补镜像验证夹具后分离制备与产物审计 |
| `distributions/fnos/scripts/umi-ota.py` | fnOS 维护者 | OTA 策略变更时拆分检查与执行，并保持安装入口 |
| `tools/build/kernel-release.py` | 发布维护者 | 有发布服务替身时分离证据审核与托管操作 |
| `tools/verify/docs_governance.py` | 工具维护者 | 下次扩展规则前分离文档结构与事实检查 |
| `tools/verify/tests/test_docs_governance.py` | 工具维护者 | 下次扩展夹具时按规则类别拆分测试 |
