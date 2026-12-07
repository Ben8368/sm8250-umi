# 证据记录模板

复制下面的代码块到验证记录或审计报告，把信息串改为 `umi-evidence`。检查器只检查字段是否齐全、格式是否有效、状态用语是否合法，不检查内容是否真实。

每行 `字段: 值`。不适用的字段写 `NOT APPLICABLE: 原因`，未知写 `UNKNOWN`，不得填造。`result` 取 PASS、FAIL、BLOCKED、NOT RUN、NOT APPLICABLE、UNKNOWN。

| 等级 | `result: PASS` 另需的字段 |
| --- | --- |
| L0 | 无 |
| L1 | `source_sha` |
| L2 | `origin`、`repository`、`branch`、`source_sha`、`linux_sha` 或 `firmware_sha`、`profile`、`toolchain`、`config`、`artifact_sha256` |
| L3 | L2 全部，加 `device`、`variant`、`authorization` |

`origin` 取 `ci` 或 `local`；`ci` 需整数 `ci_run_id` 与 `ci_attempt`。模拟器环境不得记为 L3；QEMU 记录写明固件、输入与限制。

```umi-evidence-template
level: L2
claim: 被验证的具体对象与结论
result: PASS
date: YYYY-MM-DD
environment: 主机或运行器、系统、固件、模拟器版本
origin: ci
repository: OWNER/REPO
branch: 分支名
source_sha: 40 位小写十六进制
linux_sha: 40 位小写十六进制
firmware_sha: 固件源码 SHA，内核记录不适用时写 NOT APPLICABLE
profile: 构建 profile
toolchain: 编译器与关键工具版本
config: 配置来源与摘要
device: 型号（仅 L3）
variant: 面板或硬件变体（仅 L3）
authorization: 授权记录的位置（仅 L3）
artifact_sha256: 64 位小写十六进制
commands: 实际执行的命令
exit: 退出码
scope: 实测范围
not_covered: 未覆盖项
ci_run_id: 整数
ci_attempt: 整数
```
