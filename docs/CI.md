# 自动检查与 CI

## 命令

```bash
python -B tools/verify/docs_governance.py
python -B tools/verify/source_size.py
python -B tools/verify/check-repository.py
python -B -m unittest discover -v -s tools/verify/tests
bash tools/verify/ci-check.sh
```

`check-repository.py` 包含文档与源码行数检查；跨平台 Repository 作业也单独执行两项检查。`ci-check.sh` 需要 Bash、`dtc`、`python3-yaml` 与 `patch`；缺依赖时记为 BLOCKED，不记 PASS。Linux Stable 选源及补丁应用回归通过临时 Git 仓库和本地 mock 运行，不下载内核。检查器只读、离线、仅用标准库（`check-repository.py` 另需 `yaml`）。

## 检查内容

- 必需文档存在，文件为 UTF-8、LF，无 BOM。
- 行数与字符预算（表在 GOVERNANCE）。
- 活动文档的相对链接、锚点与适用的反引号路径须有效；录入范围由 [GOVERNANCE](GOVERNANCE.md) 管理。
- 已退役路径不出现在现行文档。
- 能力表 ID 和状态有效；两份 README 分别检查必需摘要标记、合法 ID 与状态，并核对双语一致性。发布标记只检查词汇与双语一致性。
- 证据记录检查等级、身份、日期、结果与退出码等字段的一致性，见[模板](templates/evidence-record.md)。
- ADR 编号、状态与索引一致；风险与技术债 ID 唯一。
- 归档记录有日期与范围，历史文档已登记。
- 扫描本机路径及常见敏感字面量、产物后缀和二进制特征；脚本与历史也扫描敏感内容。仅对既有 DTB 基准按准确路径和 EDK2 来源锁的摘要放行；非完整秘密或二进制扫描器。

## 范围类别

在 [GOVERNANCE](GOVERNANCE.md) 的“范围”表登记，只放宽对应检查，不放宽预算与证据格式。

| 类别 | 含义 |
| --- | --- |
| history | 带日期的历史记录；不检查其传出链接、退役路径与本机路径。活动文档链接到历史的目标与锚点仍检查 |
| local-path | 混合文档中允许引用外部证据归档的本机路径 |
| legacy-ok | 来源与历史说明，允许旧名称与旧路径 |
| third-party | 导入快照不做文档链接等结构检查；敏感内容扫描仍适用 |

## 源码行数范围

源码行数扫描 Git 已追踪和未忽略的新文件，通过源码后缀、构建文件名和 shebang 识别。受门禁源码的黄灯打印路径与行数；缺少或残留的 TD-005 台账项、红灯源码均返回非零。C/C++ 与设备树只在超过 300 行时输出 INFO，不受行数门禁。规则见 [QUALITY](QUALITY.md)。

源码行数仅排除 [来源锁](architecture/source-locks.md) 的五个导入源码目录，以及 `tools/verify/source_size.py` 中按路径和 SHA-256 锁定的两份 DTS 参考输入（ABL Armbian 基线、内核 donor 基线）。参考输入缺失或字节变化会拒绝通行，不豁免同目录的其他文件。

## 覆盖边界

Linux 主机回归用合成 donor/DTBO 检查充电 RAM 打包和拒绝路径，并检查无线 DTB 脚位及已暂存的充电代码；不构建完整 lab 内核，不验证真实 ABL、充电器或真机。Linux `checks` 另运行 Modem 合成协议测试、ASan/UBSan 和 ARM64 交叉构建及 QEMU user-mode CLI 检查，覆盖范围限于主机夹具与参数解析。
检查器只覆盖结构、格式与已登记的事实标记，不判断内容是否真实，也不代表构建、主机测试或真机验收通过（等级见 [QUALITY](QUALITY.md)）。通过检查不等于功能可用，不等于允许合并或发布。

## 实时托管状态

标签、Release、PR 与运行记录以托管平台为准。可在本机用 `gh` 只读查询，例如 `gh run view <run> --json headSha,attempt`。CI 内不查询托管平台，也不使用凭据。

## 工作流约束

- 仓库矩阵的 macOS lane 使用 GitHub 托管的 `xcode-27`（当前为 macOS 27、arm64），并检查 `uname -m`，不运行 Intel macOS。该 runner 是 CI 主机，不代表 Umi 设备验收。
- 动作按完整提交 SHA 固定，注明版本。
- 顶层 `permissions: contents: read`，不加写权限。
- `actions/checkout` 设 `persist-credentials: false`。
- 不使用 `pull_request_target`，不引用 `secrets`。
- 文档与检查器改动的 CI 不下载固件、镜像或厂商文件。
