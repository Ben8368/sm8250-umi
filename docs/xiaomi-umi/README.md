# SM8250-UMI · 小米 10（Umi）

本页是小米 10（板级 ID `xiaomi-umi`，手机代号 `umi`）的设备入口：路线、引导约束和安全红线。能力与验证状态见[能力表](capabilities.md)，本页不重复。

使用 `./tools/build/image.sh` 处理镜像，通过 `./tools/build/kernel.sh` 查询和编译 Linux `7.3.y`（实验迁移目标）或显式选择 `6.18.y`。`locked` 用于复现 `6.18.60`。[许可证](../../LICENSE) · [源码与版权声明](../../NOTICE.md)

---

## 项目与源码来源

本适配属于独立的 SM8250-UMI 仓库。它的结构源自迁移前的 FnNAS 派生仓库 [`Ben8368/fnnas`](https://github.com/Ben8368/fnnas)（上游 [`ophub/fnnas`](https://github.com/ophub/fnnas)），迁移后不再以 FnNAS 为构建入口或同步对象，见[迁移报告](../architecture/migration-report.md)。更早的适配源 `Ben8368/fnos-xiaomi-umi` 在 2026-12-07 核验时无法解析（状态 UNKNOWN）。硬件与引导基线来自 `misaka-link/umi-linux` 的 [`v2026-09-27`](https://github.com/misaka-link/umi-linux/releases/tag/v2026-09-27)，在其上实现小米 10 的 ABL v2、DTBO、内核及 initramfs 板级适配。版权与许可以 [NOTICE](../../NOTICE.md) 为准。

### 硬件与源码参考项目

| 参考仓库 | 参考方向与用途 |
|---|---|
| [`misaka-link/umi-linux`](https://github.com/misaka-link/umi-linux) | **本项目起点基线**：已真机验证的小米 10 Debian 13 引导链（ABL `__symbols__` + `/abl_ovf` 锚点、`qcom,kona` compatible 修复）、QCA6390 WiFi 6、USB NCM/ACM 双通道、Adreno 650 GPU、Venus 硬编解、PM8150B 充电控制与息屏服务 |
| [`colorgarden/umi-mainline`](https://github.com/colorgarden/umi-mainline) | 小米 10（`umi`）主线内核适配参考：DSI 面板显示、背光控制、ST FTS 触摸屏、电池/热敏电阻与设备树改进 |
| [`LineageOS/android_kernel_xiaomi_sm8250`](https://github.com/LineageOS/android_kernel_xiaomi_sm8250) | 小米 SM8250 下游内核与板级硬件定义参考（GPIO、电源域、传感器、面板时序与外设参数核对） |

---

## 选择路径

| 目标 | 入口 |
|---|---|
| 安装当前原生 fnOS | [入门](getting-started.md) → 随包 `FLASH.md` |
| 日常运维与排障 | [运维](operations.md) · [排障](troubleshooting.md) |
| 保留 Android 做内核诊断 | [RAM 探针](ram-probe.md) |
| 自行构建 / 发布 | [构建](build.md) · [发布](release.md) |
| 查看能力与验证状态 | [能力表](capabilities.md) |
| 历史 Debian（已退役） | [外链说明](legacy-debian.md) |

## 原生 fnOS 适配架构

`./tools/build/image.sh` 校验锁定的 ARM64 UEFI ISO `trimfs.tgz` 用户态并组装原生镜像；默认 CSOT 90 Hz。RootFS 使用 Btrfs 顶层 ID 5。此布局不表示任意 OTA 组合均已受支持。

当前固件开发主线是 ABL 之后的 U-Boot ARM64 EFI 路径；ABL 直接加载 Linux（Android Boot v2）是冻结的过渡与复现路径。细节见[启动架构](../architecture/boot-architecture.md)、[Umi U-Boot 启动设计](../architecture/umi-uboot-boot.md)与[Umi Recovery 安装设计](../architecture/umi-recovery.md)。

```
上电 → BootROM / XBL → 小米 ABL（需已解锁 BootLoader）
  │
  └──→ boot 分区（Android Boot v2 封装）→ U-Boot ARM64 EFI 固件
          ├──→ 独立 RAM Recovery：接收主机已校验 ISO 并组装的 rootfs.img，写入系统分区
          ├──→ userdata Btrfs 启动槽 → 已安装 fnOS（current/previous 清单与试启动）
          └──→ 标准 EFI 入口：USB 介质与 EFI 应用手动发现（物理介质待验）
```

ABL 过渡路径仍为 `boot` 分区中的 Linux 6.18.y 内核、带 `__symbols__` 与 `/abl_ovf` 锚点的 umi DTB 和 initramfs；`dtbo` 分区在原生完整包中使用随包已校验 DTBO，stock-DTBO 调试档保留原厂。

---

## 一、三个必须知道的“引导硬约束”

以下约束主要适用于 ABL 过渡路径与全量镜像的 DTB/DTBO 预检；U-Boot 路径仍执行构建侧预检，命令见[构建指南](build.md)。

1. **DTB 必须带 `__symbols__` 与 `/abl_ovf` 锚点树**
   小米 ABL 会把原厂 `dtbo` 中的 overlay 叠加到 base DTB 上，依赖符号表定位。基础 DTB 内包含 **152 个 `/abl_ovf` 占位锚点**（按原厂 dtbo fixups 列表生成）。缺失会导致 **设备秒进 fastboot**，无法进入内核。当前构建链通过 `verify-dtb.py` / `check-installed-dtbo.py` 校验。
2. **内核 Image 中的 `qcom,kona` 等长补丁**
   ABL 会将根节点 compatible 覆写为 `qcom,kona*`，而内核 `ubwc_config.c` 原表仅登记了 `qcom,sm8250`，会导致匹配失败（`EINVAL`）进而影响 mdss / GPU 初始化。基线通过在内核中将 `"qcom,sm8250"` 等长替换为 `"qcom,kona"`（或直接在源码修改 `ubwc_config.c`）来解决，这也是后续切到 `6.18.60` 源码编译时必须保留的修复。
3. **`dtbo` 策略按流程区分**
   ABL 需要可叠加的 overlay。**历史 Debian** 与 stock-DTBO 调试档必须使用原厂 `dtbo.img`；**当前原生完整包**使用随包、已按官方摘要与本次 DTB 校验过的 DTBO，按 `FLASH.md` 写入。本仓库不内嵌厂商专有二进制。

---

## 二、分区注意事项

### 绝对不要擦除的分区

原生完整包在获授权后依次写入 `dtbo`、`boot`、`userdata` 并重启；历史 Debian 通常写 `boot`/`userdata` 并刷回原厂 `dtbo`。以下分区一旦擦除，**基带 / IMEI / WiFi 出厂 MAC 会永久丢失且无法恢复**：

```text
modemst1  modemst2  fsg  fsc  persist  mdm1m9kefs1  mdm1m9kefs2  mdm1m9kefs3
```

- 刷机工具请使用 **MiFlash2020 自带的新版 fastboot**（避免旧版 fastboot 的 sparse 截断问题）。
- **不要读取 `/sys/bus/nvmem/devices/qfprom0/nvmem`（efuse）** 或其他已断电外设的 MMIO，否则可能触发异步 SError 导致 Kernel panic。

---

## 三、目录结构与构建链

用 `./tools/build/image.sh --help` 查看镜像操作，用 `./tools/build/kernel.sh query` 查询可编译的 Linux 源码版本。

[构建目录说明](../architecture/repository-layout.md) · [SM8250 构建实现](../architecture/qualcomm-port-history.md) · [Umi 构建指南](build.md)

---

## 四、文档索引

| 文档 | 内容 |
|---|---|
| [`capabilities.md`](capabilities.md) | 设备能力与验证状态（唯一权威） |
| [`getting-started.md`](getting-started.md) | 当前原生 fnOS 安装入口与首启 |
| [`operations.md`](operations.md) | USB、WebUI、日志与日常运维 |
| [`troubleshooting.md`](troubleshooting.md) | 用户向故障排查 |
| [`build.md`](build.md) | 内核选版、ISO 用户态校验与镜像组装 |
| [`release.md`](release.md) | 产物状态、提升、校验与发布 |
| [`ram-probe.md`](ram-probe.md) | 保留 Android 的 Fastboot RAM 探针 |
| [`ram-recovery.md`](ram-recovery.md) | 独立 RAM Recovery（开发预览） |
| [`native-ota.md`](native-ota.md) | 原生 OTA 方案与证据边界 |
| [`legacy-debian.md`](legacy-debian.md) | 已退役的独立 Debian 适配说明（外链） |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | 本地检查、PR 拆分与许可边界 |
| [`RELEASE-NOTES.md`](RELEASE-NOTES.md) | GitHub Release 正文模板 |
| [`evidence/btrfs-p0/`](evidence/btrfs-p0/README.md) | Btrfs P0 RAM 验收证据 |
| [`NOTICE.md`](../../NOTICE.md) | 版权声明与源码出处 |

实现侧验收与布局说明：[`flash-acceptance.md`](flash-acceptance.md) · [`known-issues.md`](known-issues.md) · [`umi-storage-layout.md`](umi-storage-layout.md)。迁移前的能力矩阵原文见[归档](../archive/research/2026-12-07-umi-baseline-capability-matrix.md)。

---

## 五、下载说明

发布状态与历史 Release 的来源见 [release.md](release.md)。大体积镜像不进 Git。独立 Debian 适配已退役，历史成品仅见 [外链说明](legacy-debian.md)。
