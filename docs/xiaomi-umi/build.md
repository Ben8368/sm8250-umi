# SM8250-UMI 构建指南 · 小米 10（Umi）

本文适用于独立项目的 `xiaomi-umi`。命令均从仓库根目录执行。

## 本地构建、可选 CI

本地构建和 CI 都是可选产物来源；正式验收与发布必须绑定同一组来源记录。

- 工作流以独立项目的 `main` 为默认分支。迁移前仓库 `Ben8368/fnnas` 的历史提交不在本仓库历史中，见[端口历史](../architecture/qualcomm-port-history.md)。
- 在线选源从 Linux Stable 解析最高正式 `6.18.y`，编译和回归使用同一 Linux commit。`locked`（当前为 `6.18.60`）和具体版本仅用于复现。
- 补丁必须零 fuzz，或由反向应用证明已经存在。跳过项必须匹配补丁名称和摘要并记录理由；未知冲突立即停止。
- 每个产物记录源码完整 SHA、Linux SHA、profile、包 SHA-256 和构建/审计日志。使用 CI 时另记录 Run ID、Attempt、工作流路径和实际结果；不得用本地测试推断 CI 成功。
- `Build Umi kernel` 默认 profile 为 `csot-90`。对同一源码重跑 CI 时使用 `gh run rerun RUN_ID --repo OWNER/REPO`，并记录新的 Attempt。

## 原生 fnOS 真机验收

推荐本地编译后用 `native-local-debug` 组装。也可使用 `Build Umi kernel` 的候选包，随后执行 `native-debug` 或 `native-acceptance`。构建和 CI 不写设备。

当前真机记录已覆盖完整包刷写、WebUI 和存储；以 [`flash-acceptance.md`](../flash-acceptance.md) 与 [`umi-storage-layout.md`](../umi-storage-layout.md) 的实际范围为准。OTA 仅观察到 `1.1.31 → 1.2.1202` 混合包安装后继续启动 Umi 内核，不外推为任意版本受支持。

完整输出包含 `boot.img`、`rootfs.img`、`dtbo.img`、`lineage-dtbo.json`、`SHA256SUMS` 和 `FLASH.md`。获得明确授权后，按随包文档执行 `dtbo → userdata → boot`，不要求 RAM 探针。保留 Android 时改用 [RAM 探针](ram-probe.md)。

若使用 CI 清单（含源码仓库、分支、SHA、profile、Run ID、Attempt、包摘要）：

```bash
./tools/build/image.sh native-acceptance /path/to/fnos-acceptance.tsv
```

输出默认位于 `out/umi-fnos-<profile>-<run>-<attempt>/`。安装、摘要校验、sparse 转换和验收均以随包 `FLASH.md` 为准。

## Umi 内核入口

```bash
./tools/build/kernel.sh query auto
./tools/build/kernel.sh query locked
UMI_KERNEL_VERSION=auto ./tools/build/kernel.sh "$DONOR_BOOT" "$KERNEL_WORK"
```

`auto` 解析最高正式 `6.18.y`。`locked` 保留历史 6.18.60 的选源标识。当前 fnOS TRIM 栈在该版本的 0015 补丁处冲突，原生构建应使用已验证的目标版本。镜像工具可从发布仓库选择相同刷新率的已提升内核。

```bash
./tools/build/image.sh kernel query --repo "$RELEASE_REPO" --version auto --refresh 90
```

本地编译可复用 CI 构建脚本，但不依赖 Actions：

```bash
UMI_KERNEL_VERSION=auto PACKAGE_UMI_KERNEL=true \
  bash tools/build/ci-build.sh csot-90 "$NEW_KERNEL_WORK"
```

从 `$NEW_KERNEL_WORK/evidence/` 读取 `project.sha`、`kernel-source.tsv`、包文件和摘要，不要手工猜测来源字段。

### 离线重放

`LINUX_PIN` 指向已核对的 `kernel-source.tsv`（一行，版本、制表符、完整提交）。`LINUX_STABLE_CACHE` 为含该版本标签与对象的本地 Git 仓库或 bundle。`BASE_INPUTS` 存放固定 boot donor。生成内核包时还需要 OpenZFS 源码归档，可放在同一目录或通过 `UMI_ZFS_ARCHIVE` 指定。按相同工具链和 Kbuild 环境重放，保存 `evidence/` 下的工具版本、最终暂存源码摘要、输入摘要、补丁清单与顶层校验表。证据目录随包归档，内核包的结构和校验格式沿用原有约定。

```bash
unshare -n env UMI_LINUX_PIN="$LINUX_PIN" KERNEL_BUNDLE="$LINUX_STABLE_CACHE" \
  UMI_BASE_INPUT_DIR="$BASE_INPUTS" PACKAGE_UMI_KERNEL=true \
  bash tools/build/ci-build.sh csot-90 "$NEW_KERNEL_WORK"
```

字节对照还需锁定构建目录、工具版本及并行度。`pahole` 1.25 的并行 BTF 编码对同一 ELF 可产生不同字节，导致 `Image`、模块和 Boot 镜像摘要变化；需要排除该变量时，两侧均设 `JOBS=1`，不要据配置或模块清单相同判定二进制相同。

内核打包及 lab 构建要求同一干净的源码提交。有未提交改动时，使用默认关闭打包的内核开发构建输出进行主机对比。原生镜像可用 `FNOS_OFFLINE=1` 强制选择本地内核包、官方底包归档、指定索引的本地 DTBO，以及通过 `UMI_RAID_GLIBC_DEB` 和 `UMI_BLUEZ_DEB` 提供的 RAID glibc 与 BlueZ 缓存归档；两者均须预先存在。配合 `native-local-debug` 和已校验的固件归档使用。

## 充电实验镜像

在 Linux 本地文件系统内用 `ci-build.sh lab-90` 构建。`CSOT_RX_PROFILE=off` 测有线 PD/PPS，`buck` 测 RX1619 通过 SMB5 给电池充电。其余模式与硬件边界见[充电专题](../../devices/xiaomi/umi/kernel/csot/WIRELESS-RX.md)。

```bash
unshare -n env UMI_LINUX_PIN="$LINUX_PIN" KERNEL_BUNDLE="$LINUX_STABLE_CACHE" \
  UMI_BASE_INPUT_DIR="$BASE_INPUTS" CSOT_RX_PROFILE=off \
  bash tools/build/ci-build.sh lab-90 "$NEW_LAB_WORK"
unshare -n bash tools/build/pack-charging-lab.sh "$NEW_LAB_WORK" "$STOCK_DTBO" "$DTBO_INDEX" "$NEW_RAM_OUTPUT"
```

构建另一档时须换用新的工作目录和输出目录，并将 `CSOT_RX_PROFILE` 改为 `buck`。构建与打包须使用同一干净提交；旧实验构建若没有完整清单，应重建，不能用手工补写的元数据替代。打包需 `unpack_bootimg`，常规 gzip 超出 ABL 加载窗口时还需 `libdeflate-gzip`。

打包先核验构建证据、有效配置和 RX 档位，从同一提交编译 RAM 诊断 initramfs，对最终 DTB 做指定原厂 DTBO 预检，并解包复核内核、initramfs 与 DTB。验证全部通过才生成最终目录，其清单覆盖镜像及同目录证据。分别归档 `off` 和 `buck` 的构建日志及输出清单，按[证据模板](../templates/evidence-record.md)记录源码和 Linux SHA、有效配置、工具链、预检和镜像 SHA-256。主机检查不代替真机验收；这里只用于授权后的临时 RAM 验收。

## 官方底包和原生镜像

原生镜像使用已核验的官方 fnOS ARM64 底包、校验过的 Umi ABL donor 和用户有权取得的固件。`sources/fnos-upstream.lock` 固定已真实下载和核验的 `rockchip_1253`；仅有待核验 URL 的锁文件不能作为构建输入。

安装依赖：

```bash
sudo apt-get update
sudo apt-get install -y python3-guestfs libguestfs-tools btrfs-progs rsync \
  mkbootimg cpio kmod initramfs-tools-core uuid-runtime
```

构建机还需可用的 libguestfs appliance 内核。工作目录使用原生 Linux 文件系统，不要放在 WSL 的 `/mnt/c`、`/mnt/d` 等挂载点。

下载、只读审计并组装：

```bash
./tools/build/image.sh download /path/to/fnos.img.xz

sudo env FNOS_PYTHON=/usr/bin/python3 \
  LIBGUESTFS_BACKEND=direct LIBGUESTFS_BACKEND_SETTINGS=force_tcg \
  ./tools/build/image.sh inspect /path/to/fnos.img.xz --sha256 locked \
    --output /path/to/audit --rootfs-archive /path/to/rootfs.tar

sudo ./tools/build/image.sh native \
  /path/to/fnos.img.xz /path/to/umi-boot-donor.img \
  /path/to/firmware.tar "$FIRMWARE_SHA256" /path/to/new-output --repo "$RELEASE_REPO" --refresh 90

(cd /path/to/new-output && sha256sum -c SHA256SUMS)
```

`native` 只消耗已提升的内核；没有符合版本和 profile 的 Release 时停止。输出目录必须不存在。`build` 是面向手工目录的低层入口，不等于官方底包审计。

固件归档只允许包含用户有权取得的 `qcom/`、`ath11k/` 常规文件和明确允许的 QCA6390 蓝牙固件。最低要求包括：

```text
qcom/sm8250/a650_zap.mbn
qcom/a650_gmu.bin
qcom/a650_sqe.fw
qcom/sm8250/xiaomi/elish/venus.mbn
qca/htbtfw20.tlv
qca/htnv20.bin
```

构建记录固件归档和逐文件摘要。不复制 donor `/boot`，也不套用 U-Boot 或通用分区扩容逻辑。新镜像保持已审计的 Btrfs 顶层 ID 5 布局，并将同一根 UUID 写入 ABL 命令行、initramfs 和 fstab。

本地编译和镜像组装可串联：

```bash
sudo ./tools/build/image.sh native-local-debug \
  "$FNOS_BASE" "$DONOR_BOOT" "$FIRMWARE_TAR" "$FIRMWARE_SHA256" "$NEW_OUTPUT" \
  --local-package "$PACKAGE" --source "$FULL_SHA" --linux-commit "$LINUX_SHA" \
  --profile csot-90 --package-sha256 "$PACKAGE_SHA256"
```

CI 来源使用：

```bash
sudo ./tools/build/image.sh native-debug \
  "$FNOS_BASE" "$DONOR_BOOT" "$FIRMWARE_TAR" "$FIRMWARE_SHA256" "$NEW_OUTPUT" \
  "$STOCK_DTBO" "$DTBO_INDEX" \
  --source-repo "$SOURCE_REPO" --source-branch main \
  --source "$FULL_SHA" --profile csot-90 --run-id "$RUN_ID" \
  --run-attempt "$ATTEMPT" --package-sha256 "$PACKAGE_SHA256"
```

两者使用相同的底包审计、DTBO 预检、布局及模块校验；镜像组装与真机安装分开执行。

## USB 首次配置与启动日志

原生镜像默认提供 CDC NCM 和 ACM。NCM 正常时电脑通过 DHCP 取得 `172.16.42.2/24`，首次打开 <http://172.16.42.1:5666> 创建管理员。若 NCM 已识别但 DHCP 失败，只给 USB 网卡临时设置该地址，不设网关或 DNS。

发行镜像的 ACM 串口（115200 8N1）周期输出 `UMI_BOOTLOG/1 BEGIN/END`，不提供 shell。采集：

```bash
python tools/device/capture-usb-console.py umi-console.log
```

`native-debug` 和 `native-local-debug` 支持 journal 回放；Windows 可使用：

```powershell
.\tools\device\open-usb-console.ps1
```

完整说明见[日常运维](operations.md)。外发日志前脱敏。

## 历史 Debian

独立 Debian/Armbian 适配已退役。外部历史成品见 [legacy-debian.md](legacy-debian.md)。

## 发布

内核验收与提升、标签、资产核对和公开流程见[发布与下载](release.md)。
