# 证据记录模板

复制下面的代码块到验证记录或审计报告，将围栏语言改为 `umi-evidence`。检查器验证字段及其一致性，不证明内容真实。

每行 `字段: 值`。不适用的字段写 `NOT APPLICABLE: 原因`，未知写 `UNKNOWN`，不得填造。`result` 取 PASS、FAIL、BLOCKED、NOT RUN、NOT APPLICABLE、UNKNOWN。

| 等级 | `result: PASS` 另需的字段 |
| --- | --- |
| L0 | 无 |
| L1 | `source_sha` |
| L2 | `origin`、`repository`、`branch`、`source_sha`、`linux_sha` 或 `firmware_sha`、`profile`、`toolchain`、`config`、`artifact_sha256` |
| L3 | L2 全部，加 `device`、`variant`、`authorization` |

- `date` 使用有效日历日期 `YYYY-MM-DD`。必需身份不得填空、`UNKNOWN` 或 `NOT APPLICABLE`。提交用 40 位、产物用 64 位小写十六进制，禁止全零。L2/L3 至少有一个真实的适用组件 SHA；另一个确实不适用时可省略或说明原因。
- `origin` 取 `ci` 或 `local`。CI 记录仓库、`ci_run_id`（1 至 2⁶³−1）与 `ci_attempt`（1 至 2³¹−1），运行号和次数使用无前导零的十进制整数；本地不填两项 CI 字段。
- L3 记录实测物理设备、硬件变体和授权记录引用，不填私人设备标识。主机、模拟器和 QEMU 证据不算 L3；QEMU 记录写明固件、输入与限制。

| `result` | `exit` |
| --- | --- |
| PASS | 实测命令必须返回 0；没有独立退出码时可用 `NOT APPLICABLE: 原因`（例如仅有 CI 步骤结论），说明成功判据；不得用其掩盖已知失败。 |
| NOT RUN / NOT APPLICABLE | `NOT APPLICABLE: 原因`，不得填退出码。 |
| FAIL / BLOCKED / UNKNOWN | 如实记录观察到的整数；无对应退出码则说明不适用。即使返回 0，独立的产物检查仍可能失败或被阻塞。 |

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
firmware_sha: 固件源码 SHA，内核记录可省略，或写 NOT APPLICABLE: 本次只构建 Linux
profile: 构建 profile
toolchain: 编译器与关键工具版本
config: 配置来源与摘要
device: 型号（仅 L3）
variant: 面板或硬件变体（仅 L3）
authorization: 授权记录的位置（仅 L3）
artifact_sha256: 64 位小写十六进制
commands: 实际执行的命令
exit: 0
scope: 实测范围
not_covered: 未覆盖项
ci_run_id: 正整数
ci_attempt: 正整数
```
