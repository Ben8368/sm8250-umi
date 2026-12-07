# 来源与分发规则

来源清单与许可边界见[来源锁](architecture/source-locks.md)；版本与哈希以机器可读锁文件为准；许可与版权以 [LICENSE](../LICENSE)、[NOTICE](../NOTICE.md) 和逐文件声明为准。本文只定义规则。

## 内核

- 每次构建解析最高正式 Linux Stable 6.18.y，编译与回归使用同一提交。`locked` 与具体版本只用于复现。
- 选源仅限 kernel.org 或 Stable 维护者镜像，不接受任意 URL。
- 补丁零 fuzz 或由反向应用证明已存在；未知冲突停止构建。审阅后的省略或重基需绑定准确补丁摘要并写明理由。

## fnOS 与厂商材料

- 原生 fnOS 只用已核验的官方 ARM64 归档：固定归档字节与摘要，只读检查，核验显式 Btrfs 布局、根 UUID、fstab、模块字节与 vermagic。
- 无已核验摘要的签名下载指针只作参考，不存签名查询串。
- 不提交厂商固件、donor 镜像、签名 URL、凭据、私有设备日志或构建产物。

## 记录与分发

- 每个产物记录源码 SHA、Linux SHA、profile、包 SHA-256，保留日志；CI 来源另记仓库、Run ID、Attempt。Actions 产物有保留期，晋升前取走。
- 导入的源码快照保持原样，保留许可文本与逐文件 SPDX；[LICENSES/retained.sha256](../LICENSES/retained.sha256) 校验保留的许可文本。
- 外部项目的来源、版本和结果作为外部证据另行记录，不转为本项目验收。
- 公开二进制前核对源码与再分发义务；发布只经受控本地工具，绑定准确标签、源码与真机证据。
