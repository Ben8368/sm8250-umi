# SM8250-UMI 发布与下载 · 小米 10（Umi）

Umi 固件候选按 [U-Boot 构建说明](../../boot/loaders/u-boot/README.md#构建)生成。本页也记录过渡 Linux 镜像的历史验收与复现入口。

## 当前状态

默认构建为 CSOT 90 Hz。本仓库（`Ben8368/sm8250-umi`）尚无公开 Release（2026-12-28 核对）。能力与验证状态见[能力表](capabilities.md)。

现有可下载的历史产物来自其他仓库，不属于本仓库的发布：

| 来源 | 内容 | 说明 |
|---|---|---|
| [`Ben8368/fnnas` Release](https://github.com/Ben8368/fnnas/releases) | 通过 RAM 探针验收的 `6.18.65` CSOT 90 Hz 内核；小米原厂 DTBO | 迁移前仓库，不是默认下载源；对应提交不在本仓库历史中 |
| [`misaka-link/umi-linux`](https://github.com/misaka-link/umi-linux/releases/tag/v2026-09-27) | 历史 Debian 包 | 外部项目，已退役，见 [legacy-debian.md](legacy-debian.md) |

原生 fnOS 的完整包刷写、WebUI 和存储已有真机记录。全新 1.2.1011/c1193 经 WebUI 更新至 1.2.1202/c1275，并在首次自动重启时确认新槽。证据适用于实测镜像及无挂载数据卷的场景。带卷首轮自动切换仍待验。[实测记录](evidence/uboot-webui-ota-autonomous-20261228.md)

| 产物 | 位置或名称 | 使用方式 |
|---|---|---|
| Umi 内核候选 | 本地编译包或 `Build Umi kernel` 附件 | 验证同一源码、Linux 提交和 profile |
| 已发布 Umi 内核 | `umi-kernel-*` Release 的 `<版本>-qualcomm-sm8250-xiaomi-umi-csot.tar.gz` | 由 `./tools/build/image.sh kernel query/fetch` 选择 |
| 原生 fnOS 镜像 | `native-local-debug`、`native-debug` 或 `native-acceptance` 输出 | 按随包 `FLASH.md` 写入并验收 |
| 历史 Debian 包（已退役） | `misaka-link/umi-linux` 的 `v2026-09-27` | 仅外链，见 [legacy-debian.md](legacy-debian.md) |

## 内核验收与提升

本地包和可选 CI 包都要记录源码完整 SHA、Linux SHA、profile、包 SHA-256、构建日志和真机证据。CI 来源另记录 Run ID 与 Attempt。验收结果分别记录内核、fnOS 用户态和 OTA，不互相代替。

验收 JSON 至少包含 `source_commit`、`linux_commit`、`profile`、`package_sha256`、`evidence_sha256`、`operator`、`tested_at`、`device: "xiaomi-umi"`、`scope: "kernel"` 和 `result: "pass"`。本地来源填写 `build_origin: "local"`，不填写 CI 运行字段；CI 来源填写整数 `run_id`、`run_attempt`。

原生安装验收使用 `method: "native-fastboot-flash"`，并记录 `dtbo_index`、DTBO/Boot/RootFS 摘要、实际运行内核和 Fastboot 往返结果。保留 Android 的验收按 [RAM 探针](ram-probe.md)执行。

提升本地编译包：

```bash
python3 tools/build/kernel-release.py promote \
  --source-repo "$SOURCE_REPO" --source-branch main --source "$FULL_SHA" --linux-commit "$LINUX_SHA" --profile csot \
  --local-package "$PACKAGE" --package-sha256 "$PACKAGE_SHA256" \
  --acceptance acceptance.json --evidence device-evidence.log
```

默认仅审查，不写远端。确认真机证据、来源和许可后才加：

```bash
python3 tools/build/kernel-release.py promote \
  --source-repo "$SOURCE_REPO" --source-branch main --source "$FULL_SHA" --linux-commit "$LINUX_SHA" --profile csot \
  --local-package "$PACKAGE" --package-sha256 "$PACKAGE_SHA256" \
  --acceptance acceptance.json --evidence device-evidence.log \
  --operator "$GITHUB_LOGIN" --publish
```

工具创建指向准确源码 SHA 的轻量标签，上传草稿，核对远端资产 SHA-256 和标签后才公开。失败时保留草稿供人工检查，不覆盖既有标签或资产。

标签格式：

```text
umi-kernel-<6.18.x或7.3.x>-csot-<40位源码SHA>
```

可用 `--release-repo OWNER/REPO` 发布到专用公开仓库，新仓库由维护者预先建立；工具只推准确标签，不推开发分支。镜像构建时传 `--repo OWNER/REPO`；若源码仓库不同，也须传 `--source-repo OWNER/SOURCE`。

## 镜像发布

同一发布必须使用同一次构建的 Boot、RootFS、DTBO 和内核包，并附：

- 源码 SHA、Linux SHA、profile、包与镜像 SHA-256。
- 构建和 ISO 用户态摘要校验日志；使用 CI 时附 Run ID、Attempt 和实际结果。
- `FLASH.md`、实际刷写范围、WebUI、存储、Fastboot 往返及已知未验收项。
- 根目录 [LICENSE](../../LICENSE)、[NOTICE](../../NOTICE.md) 和对应源码义务。

发布正文可使用 [RELEASE-NOTES 模板](RELEASE-NOTES.md)。本地校验：

```bash
cd out/umi-image
sha256sum -c SHA256SUMS
```

## 历史 Debian

独立 Debian 适配已退役。外部历史发布见 [legacy-debian.md](legacy-debian.md)。
