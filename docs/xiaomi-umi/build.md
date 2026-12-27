# SM8250-UMI 构建指南 · 小米 10（Umi）

本文适用于独立项目的 `xiaomi-umi`。命令均从仓库根目录执行。

## 本地构建、可选 CI

本地构建和 CI 都是可选产物来源；正式验收与发布必须绑定同一组来源记录。

- 工作流以独立项目的 `main` 为默认分支。迁移前仓库 `Ben8368/fnnas` 的历史提交不在本仓库历史中，见[端口历史](../architecture/qualcomm-port-history.md)。
- 在线选源从 Linux Stable 解析最高正式 `7.3.y` 或显式选择 `6.18.y`，编译和回归使用同一 Linux commit。`locked`（当前为 `6.18.60`）和具体版本仅用于复现。
- 补丁必须零 fuzz，或由反向应用证明已经存在。跳过项必须匹配补丁名称和摘要并记录理由；未知冲突立即停止。
- 每个产物记录源码完整 SHA、Linux SHA、profile、包 SHA-256 和构建/审计日志。使用 CI 时另记录 Run ID、Attempt、工作流路径和实际结果；不得用本地测试推断 CI 成功。
- `Build Umi kernel` 默认 profile 为 `csot`。对同一源码重跑 CI 时使用 `gh run rerun RUN_ID --repo OWNER/REPO`，并记录新的 Attempt。

## c1193

实验用途为锁定 ISO 中已安装系统的官方内核。安装器、其他 OTA 内核和常规原生构建另行处理。
输入为[锁定的 trimfs.tgz](../../distributions/fnos/sources/fnos-arm64-uefi-iso.lock)、
按[源码清单](../../devices/xiaomi/umi/kernel/sm8250-bsp.lock)保留相对路径的 Linux Stable
源码和该机已清理运行时 DTB 的参考槽。`REFERENCE_SLOT` 必须提供设备已清理的参考槽；
构建器输出因根节点已追加 `qcom,sm8250`，不能作为后续构建的参考槽输入。只在 Linux 私有目录构建。需要 Python 3.11+、
AArch64 GNU 交叉工具链、make、kmod、zstd、cpio、fdtget 和 fdtput。官方头文件中的构建工具为
ARM64，x86 主机需 QEMU binfmt 和 ARM64 sysroot。

```bash
python3 distributions/fnos/scripts/build-umi-official.py TRIMFS LINUX REFERENCE_SLOT NEW_OUTPUT \
  --firmware-archive FIRMWARE_TAR --firmware-sha256 FIRMWARE_SHA256
python3 tools/verify/official-kernel-audit.py --release 6.18.18.c1193-trim --root NEW_OUTPUT/tree
```

构建器校验归档和驱动源文件，检查外置模块 vermagic、导入符号 CRC、设备别名及早期依赖。
参考 DTB 须提供启用的 Umi CSOT 及 PM8150B 节点。BSP 构建包含 GCC、pinctrl、互连、显示、
GPU 与视频时钟。充电器依赖补齐 ADC5、VBUS 和 PMIC TCPM，ADC5 沿用项目的采样修正。
PON 使用 c1193 导出的重启 notifier，按参考 DTB 的 `mode-bootloader` 写入重启原因，并保留电源键探测。
显示加载 ABL framebuffer 的 simpledrm 及原生 MSM DRM、CSOT 面板驱动；BSP 另构建 `qcom-refgen-regulator`
并在 `msm` 前加载。构建器给参考 DTB 根节点追加 `qcom,sm8250`（供 `ubwc_config` 匹配），对 c1193
`msm.ko` 施加 `umi_official_compat.py` 的 `FBINFO_VIRTFB` 二进制补丁，并可从校验过的固件归档注入
`qcom/a650_sqe.fw`、`qcom/a650_gmu.bin` 和 ZAP（拒绝已在 Umi 上出现 PAS 失败的通用 ZAP 摘要）。
CSOT 面板 reset 使用 200 ms 低脉宽和 50 ms 释放等待，以可靠复位 bootloader 留下的活动面板。
输出官方解压 Image、定制 initramfs、参考 DTB、独立模块归档、`rootfs-network-overlay.tar`
和 audit.json。审计记录项目提交、工作树状态、构建输入摘要、BSP Linux revision 和编译器版本。
Overlay 保留根卷上的 NetworkManager 连接配置，更新 USB 服务、物理口自动连接约束和 15 秒启动等待上限。
超时仍由 systemd 记录为失败。静态 USB 配置只在创建原生镜像时写入。启用 OVS 后，
`172.16.42.1/24` 应只在 `umiusb0-ovs` 上，向主机 `172.16.42.2` 的回程也应走该接口。
若旧包已造成地址重复，需先备份并修复物理口配置，重新解包会保留现状。
主机包清单写入 `packages.tsv`；没有
`dpkg-query` 时明确记录不可用，不阻断组装。
initramfs 预加载板级驱动、QRTR、USB gadget、电源和显示模块。构建器由 `modprobe` 解析
完整依赖并在 initramfs 中复查。历史结果见[电源和网络复验](evidence/official-c1193-power-network-20261225.md)和
[显示与持久启动验收](evidence/uboot-c1193-display-20261226.md)。
新候选真机验收应记录充电器及 TCPM 的绑定、电流与保护读数、电源键和 `systemctl reboot bootloader`
往返、framebuffer 及原生 DRM 的实际画面，并分别测量有无 USB 主机时的等待及 NCM/OVS 状态。
实验前应保留原生启动和恢复路径。
完整模块目录需与根卷配套，现有原生镜像不保证具备该目录。使用
[离线发布器](../../boot/loaders/u-boot/README.md#efi-slots)只准备启动文件。
已有根卷还需部署配套的网络 overlay，根卷模块目录与 overlay 均独立于槽发布。
模块版本一致不能证明硬件可用，也不能据此启用 OTA 自动切换。
设备端实验工具 `distributions/fnos/scripts/umi-uboot-slot.py` 可由官方内核包安装后的
release 生成并发布槽，依赖同仓库 BSP 源、通用 `msm.ko` trampoline 补丁和官方 initramfs。
当前仍需手工部署 `/usr/lib/umi` 源树与 `etc/kernel/postinst.d/zz-umi-uboot-slot` 钩子；
c1275 转换和暖重启试启动、健康确认已通过，较早的失败记录由[后续真机记录](evidence/uboot-ota-trial-20261226.md)更正；真实 fnOS OTA 事务仍待验。

## 原生 fnOS 真机验收

推荐本地编译后用 `native-local-debug` 组装。也可使用 `Build Umi kernel` 的候选包，随后执行 `native-debug` 或 `native-acceptance`。构建和 CI 不写设备。

当前真机记录已覆盖完整包刷写、WebUI 和存储；以 [`flash-acceptance.md`](../flash-acceptance.md) 与 [`umi-storage-layout.md`](../umi-storage-layout.md) 的实际范围为准。OTA 仅观察到 `1.1.31 → 1.2.1202` 混合包安装后继续启动 Umi 内核，不外推为任意版本受支持。

完整输出包含 `boot.img`、`rootfs.img`、`rootfs.simg`、`dtbo.img`、`lineage-dtbo.json` 和 `SHA256SUMS`、`FLASH.md`。构建验证 raw RootFS 后自动生成刷写用 sparse 镜像。获得明确授权后，按随包文档执行 `dtbo → boot → userdata → reboot`。保留 Android 时改用 [RAM 探针](ram-probe.md)。

若使用 CI 清单（含源码仓库、分支、SHA、profile、Run ID、Attempt、包摘要）：

```bash
./tools/build/image.sh native-acceptance /path/to/fnos-acceptance.tsv
```

输出默认位于 `out/umi-fnos-<profile>-<run>-<attempt>/`。安装、摘要校验、sparse 转换和验收均以随包 `FLASH.md` 为准。

## Umi 内核入口

7.3 的 CSOT 配置启用 `CONFIG_VIDEO_QCOM_IRIS=m` 并关闭 Venus。设备树保留 `qcom,sm8250-venus`，由上游 Iris 匹配。6.18 保留原有 Venus 配置。可在设备上运行 `bash tools/verify/check-media-v4l2.sh` 检查实际 H.264 硬件编解码，fnOS 影视服务和 OpenCL 仍需单独验收。

### Qualcomm VA-API

启用 Iris 的原生 fnOS 镜像默认构建并安装 [qcom-va-driver 1.2.0](https://github.com/radxa-pkg/qcom-va-driver)，提供 `qcom` 驱动和 libva 的 `msm` 自动发现别名。源码归档及本地补丁的 SHA-256 由构建脚本校验，文件摘要写入 `/etc/umi-build/rootfs-policy.json`。Venus 镜像保持原有 VA-API 配置。

Linux 构建机需安装 Meson、Ninja、pkg-config、patch、C/C++ 编译器、ARM64 的 libva、libdrm、EGL、GLES、GBM、Vulkan 开发库及 `glslangValidator`。x86_64 构建机还需 `aarch64-linux-gnu-gcc/g++`。Debian 12 可通过启用 arm64 multiarch 安装相应的 `:arm64` 开发包。驱动启用 GPU 复制和 Vulkan 后处理，CDSP 后处理未启用。离线构建设置 `UMI_QCOM_VA_SOURCE` 指向已锁定的 1.2.0 提交归档。

SM8250 的 Iris 在当前 7.3 内核中仅公布解码格式，尚无编码队列。上游驱动的解码顺序控制也尚未由该平台内核提供。本地补丁在控制不受支持时尝试显示顺序，含重排序的视频仍可能超时。Vulkan 后处理依赖目标机可用的 Vulkan 驱动和设备访问权限。1.2.0 包含 H.264 初始帧、DMA-BUF 复制与 Vulkan 色度修复。[Linux 7.4-rc4 的 SM8250 配置](https://github.com/torvalds/linux/blob/v7.4-rc4/drivers/media/platform/qcom/iris/iris_platform_vpu2.c)仍只公布解码队列，[HFI gen2 解码顺序补丁](https://patchew.org/linux/20261029-iris-va-fixes-v1-0-44a2783f782b@radxa.com/)不适用于其 gen1 路径。更新后的驱动、后处理和 fnOS 影视实际转码仍待真机验证。

原生镜像默认构建来源锁中的独立 FFmpeg，启用 VA-API，链接目标 libva。构建机还需 GNU Make、pkg-config、目标 libva 开发文件；离线使用 `UMI_FFMPEG_ARCHIVE`。制镜像前在暂存 RootFS 内运行两个工具的 `-version`，验证该用户态的动态加载与符号解析。x86_64 构建机需安装 `qemu-user-static`。

工具位于 `/usr/local/libexec/umi-ffmpeg/`。安装后运行 `sudo bash tools/verify/check-media-vaapi.sh h264` 或传入 `hevc`。脚本用厂商工具生成测试流，使用项目工具比较解码帧摘要并检查编码和缩放。可设置 `UMI_VAAPI_BFRAMES=2` 测试重排序，或用 `UMI_VAAPI_DEVICE` 指定 render 节点。任一检查失败返回非零。

```bash
./tools/build/kernel.sh query auto
./tools/build/kernel.sh query auto-6.18
./tools/build/kernel.sh query locked
CSOT_LAB=1 UMI_KERNEL_VERSION=auto ./tools/build/kernel.sh "$DONOR_BOOT" "$KERNEL_WORK"
```

原生、generic 与 lab 开发构建默认 `auto`，解析最高正式 `7.3.y`，过滤 RC 并使用剥离后的提交 SHA。原生和 lab 可用 `auto-6.18` 解析最高正式 `6.18.y`。7.3 原生构建使用[按子系统维护的 fnOS 补丁栈和来源清单](../../distributions/fnos/kernel/patches/7.3/README.md)，遇到未知上下文冲突立即停止。`locked` 保留历史 6.18.60 的选源标识，当前 fnOS TRIM 栈在该版本的 0015 补丁处冲突。镜像工具仅选择符合晋升门禁的已发布原生内核。

`bash tools/build/ci-build.sh generic "$NEW_KERNEL_WORK"` 构建 7.3.y CSOT 90 Hz 通用内核，启用 EFI stub、独立 initramfs、USB ACM 和 QEMU PL011 控制台。此 profile 使用上游 Btrfs 和板级适配，不加载 fnOS TRIM 补丁或 NAS 配置。构建目录的 `evidence/` 是 [UEFI RAM 探针](../../boot/loaders/edk2/README.md#ram2-from-a-read-only-fat)的输入。

同一轮实验若同时编译 generic、lab 和原生内核，先运行一次 `kernel.sh query auto`，再用下文的 `UMI_LINUX_PIN` 离线重放同一个版本和提交。

原生 CSOT 构建校验 QCA6390 所在的 PCIe RC0 使用四单元 `iommu-map`。6.18.68 的 Qualcomm PCIe 驱动支持五单元格式，但 OF 核心的 `of_map_id()` 仍按四单元解析。切换格式前须确认 OF 核心与 IOMMU 调用方均支持新格式，并验证真机 Wi-Fi 枚举及 DMA。[OF 上游改动](https://github.com/gregkh/linux/commit/ccb2fd725d411265df8f7ce12a66c226b16014e6) · [SM8250 DTS 上游改动](https://github.com/gregkh/linux/commit/c41749e9554d4e03e7074f5d1e46140bc4ac77bd)

```bash
./tools/build/image.sh kernel query --repo "$RELEASE_REPO" --version auto
```

本地编译可复用 CI 构建脚本，但不依赖 Actions：

```bash
UMI_KERNEL_VERSION=auto PACKAGE_UMI_KERNEL=true \
  bash tools/build/ci-build.sh csot "$NEW_KERNEL_WORK"
```

从 `$NEW_KERNEL_WORK/evidence/` 读取 `project.sha`、`kernel-source.tsv`、包文件和摘要，不要手工猜测来源字段。

### 离线重放

`LINUX_PIN` 指向已核对的 `kernel-source.tsv`（一行，版本、制表符、完整提交）。`LINUX_STABLE_CACHE` 为含该版本标签与对象的本地 Git 仓库或 bundle。`BASE_INPUTS` 存放固定 boot donor。生成内核包时还需要 OpenZFS 源码归档，可放在同一目录或通过 `UMI_ZFS_ARCHIVE` 指定。按相同工具链和 Kbuild 环境重放，保存 `evidence/` 下的工具版本、最终暂存源码摘要、输入摘要、补丁清单与顶层校验表。证据目录随包归档，内核包的结构和校验格式沿用原有约定。

```bash
unshare -n env UMI_LINUX_PIN="$LINUX_PIN" KERNEL_BUNDLE="$LINUX_STABLE_CACHE" \
  UMI_BASE_INPUT_DIR="$BASE_INPUTS" PACKAGE_UMI_KERNEL=true \
  bash tools/build/ci-build.sh csot "$NEW_KERNEL_WORK"
```

字节对照还需锁定构建目录、工具版本及并行度。`pahole` 1.25 的并行 BTF 编码对同一 ELF 可产生不同字节，导致 `Image`、模块和 Boot 镜像摘要变化；需要排除该变量时，两侧均设 `JOBS=1`，不要据配置或模块清单相同判定二进制相同。

内核打包要求同一干净的源码提交。有未提交改动时，使用默认关闭打包的内核开发构建输出进行主机对比。原生镜像可用 `FNOS_OFFLINE=1` 强制选择本地内核包、锁定的 ISO `trimfs.tgz`、指定索引的本地 DTBO，以及通过 `UMI_RAID_GLIBC_DEB`、`UMI_BLUEZ_DEB` 和 `UMI_REGDB_DEB` 提供的缓存归档；三者均须预先存在。配合 `native-local-debug` 和已校验的固件归档使用。

## ISO 用户态和原生镜像

### 重复构建时定位输入

先检查上次使用的 Linux 构建环境和私有输入目录。`native-acceptance` 默认从 Linux 的
`${XDG_CONFIG_HOME:-$HOME/.config}/sm8250-umi/acceptance/` 读取 `trimfs.tgz`、
`firmware.tar` 和 `firmware.sha256`，也可用第二个参数指定目录。`boot-donor.img`
存在时复用并核对锁定摘要，缺少时脚本自动下载。此入口还会自动获取官方 LineageOS
Umi DTBO 并校验。私有固件归档需由有权取得的本地来源提供，脚本目前不会下载它。

Windows 主机应先确认实际 Linux 环境及其原生文件系统位置。检查已有私有缓存、上次
构建日志和输入清单后再报告缺失。仓库的 `out/` 是可选缓存位置，存在与否取决于主机。
建议在私有目录保留输入路径、来源、SHA-256、源码和内核提交、CI 运行编号及构建日志；
跨会话只记录位置和获取方法，勿提交固件、用户态或凭据。缺失输入时明确区分可自动
获取的物料和需要本地提供的物料。完成组装和校验后再通知操作者连接设备。

### 并行准备与组装顺序

内核 CI 或本地编译可与 Linux 环境准备、锁定的 fnOS 用户态与 donor 下载、
固件归档准备、官方 DTBO 元数据与镜像下载并行。各任务使用独立暂存目录，完成后
分别核对来源和摘要。已有的 `lineage-dtbo.py --cache` 仅复用与最新官方摘要
一致的镜像；当前 `native-acceptance` 仍自行获取 DTBO。

组装前需汇合内核包及来源记录、用户态、donor、固件和 DTBO。最终 DTB 与
DTBO 的保护检查依赖内核包，Boot 与 RootFS 绑定同一个生成的 UUID。
`build-native.sh` 完成暂存和模块安装后，并行构建 Boot 与 RootFS。Boot 只读取暂存的
ZAP 固件，RootFS 读取已完成的目录树。两者均成功后执行布局和 RootFS 校验，再转换
sparse。全部完成后生成校验清单并通知刷写。磁盘或内存紧张时可设置
`UMI_PARALLEL_ASSEMBLY=0` 使用串行组装。成品的 `build-timings.tsv` 记录各阶段秒数与
退出码，包含在校验清单中。并行阶段耗时不可直接相加作为总耗时。
并行模式下，原始 RootFS 的 SHA-256 与 sparse 转换同时读取已完成的镜像。两者均成功后
才生成最终校验清单。`raw_hash` 记录原始镜像摘要耗时，日志另记录最终清单耗时。
`native-acceptance` 在提权前校验该参数，并将其显式传给组装进程。
组装入口将 sparse 的摘要计算留给最终 `SHA256SUMS`，避免重复读取大镜像。转换器生成
Android sparse v1.0 RAW-only chunks，展开后与 raw 镜像字节一致，避免镜像范围内的全零区段被 Fastboot 跳过。
这不会清除目标分区超出 raw 镜像长度的尾部，也不会清除其他分区。全新设备验收若要求清除这些范围，需由单独的维护流程处理并记录。单独运行 `make-sparse-image.sh` 时仍输出摘要。
并行任务应限制磁盘与内存占用，避免同时写入同一输出目录或复用未完成文件。
可用 `UMI_LINEAGE_DTBO_CACHE=/path/to/dtbo.img` 提供预下载的 DTBO；入口仍查询官方
最新元数据，仅在长度和摘要一致时复用。可在内核编译期间用 `lineage-dtbo.py` 在独立
目录准备该文件。

内核与 OpenZFS 使用 `JOBS` 指定 make 并发数，默认取 `nproc`。可先比较相同来源、
工具链与缓存条件下的 `JOBS=8` 和 `JOBS=16`，同时记录总耗时、峰值内存与交换空间。
例如使用 `/usr/bin/time -v` 包裹 `tools/build/ci-build.sh`。内存不足或磁盘繁忙时降低
并发数。不同并行度可能改变 BTF 编码字节，需逐次保留产物摘要。

### 2026-12-22 本地计时

在同一 WSL2 主机上，复用 `39b9733` 内核包进行两次热缓存组装。`770b9ad` 的
镜像组装耗时 10 分 35 秒，RootFS 准备 211 秒、生成 127 秒、sparse 转换 110 秒。
`1064b27` 将原始镜像摘要与 sparse 转换重叠，组装耗时 8 分 46 秒，RootFS 准备
195 秒、生成 113 秒、原始摘要 52 秒、sparse 转换 78 秒，最终清单 15 秒。
两次均无交换，后一轮全部 `SHA256SUMS` 项复核通过。热缓存和磁盘负载未严格固定，
总耗时差异不能全部归因于并行优化。另一次已有镜像的热缓存摘要测试中，两文件串行
24.83 秒、并行 20.73 秒，摘要一致。

WSL2、16 个逻辑 CPU、约 15 GiB 内存，使用 `JOBS=16` 和 Linux 7.3.10。基线
`39b9733` 的内核构建耗时 13 分 16 秒，镜像组装耗时 11 分 24 秒。并行组装实现
复用同一内核包时耗时 12 分 35 秒，其中 RootFS 准备 262 秒、Boot 7 秒、RootFS
187 秒、布局校验 3 秒、RootFS 校验 17 秒、sparse 转换 114 秒。此轮同时进行刷写，
缓存和磁盘负载也有差异，耗时不能用于推断并行加速比例。后续比较应固定输入、缓存和
磁盘负载。WSL 建议使用 Linux 原生文件系统，支持 reflink 的文件系统可减少暂存复制。

原生镜像只使用官方 fnOS ARM64 UEFI ISO 1.2.1011 内的 `trimfs.tgz` 用户态。各来源均按[来源锁](../../distributions/fnos/sources/fnos-arm64-uefi-iso.lock)校验长度和 SHA-256。Rockchip 磁盘镜像不作为构建输入。

构建时可直接传本地归档路径。在线原生入口的第一个参数填 `-` 时自动选择锁定版本。先复用本地归档或已下载的匹配 ISO，再通过已登录的 GitHub CLI 从 `Ben8368/sm8250-umi` 的草稿 `fnos-userland-1.2.1011-iso-11b5fb19` 下载 `trimfs.tgz`。草稿不可用时才回退到官方 ISO。文件校验失败会停止。离线构建须显式提供本地归档。

```bash
python3 -B tools/source/stage_fnos_userland.py
# 等价于默认选择
python3 -B tools/source/stage_fnos_userland.py --locked
# 单独查询官网当前 UEFI ARM ISO
python3 -B tools/source/stage_fnos_userland.py --latest
# 已有官方 ISO 时可离线提取
python3 -B tools/source/stage_fnos_userland.py --iso /path/to/fnos.iso
```

默认输出到 Git 忽略的 `out/fnos-userland/`，也可通过 `--output-dir` 指定仓库外目录。脚本记录官方 MD5 与实测 SHA-256 至 `source.json`；`--locked` 与 `--iso` 也会写入该记录。遇到新版本时先按 ISO 文件名分目录，再按已验证 ISO SHA-256 保存不可变候选目录，避免并发运行混用 ISO 与归档；项目来源锁不会自动更新。原生镜像仍要求锁定摘要，新版本需审阅后更新来源锁。

固件归档与 ISO 用户态分开准备。复用用户态时先用 `sha256sum -c SHA256SUMS` 校验版本目录，再由构建入口比对来源锁。

安装依赖：

```bash
sudo apt-get update
sudo apt-get install -y python3-guestfs libguestfs-tools btrfs-progs rsync \
  mkbootimg cpio kmod initramfs-tools-core uuid-runtime libdeflate-tools
```

构建机还需可用的 libguestfs appliance 内核。工作目录使用原生 Linux 文件系统，不要放在 WSL 的 `/mnt/c`、`/mnt/d` 等挂载点。

Windows 与 WSL 若使用独立检出，在实际构建目录核对 `git rev-parse HEAD`、`git status --short` 和改动脚本的 SHA-256。Ubuntu 24.04 x86_64 的 Iris 构建需启用 arm64 multiarch，让 arm64 软件源指向 Ubuntu Ports，主机源限定 amd64。

原生入口在下载 DTBO 和解包用户态前检查 donor 模块、Iris 构建依赖和 ABL 内核加载空间。单独复查可运行 `bash distributions/fnos/scripts/preflight-initramfs.sh "$DONOR_BOOT" "$KERNEL_DIR"`，内核目录使用已校验并完整解包的内核包。若 libdeflate 压缩后仍超限，先对照可启动构建的链接器版本、`CONFIG_RELR` 和编译选项。保留原加载地址及重叠检查。不要仅凭 `KCFLAGS=-Os` 缩小后的尺寸判定可启动。工具链变更后在新目录重编内核与模块，记录包摘要，按[诊断流程](ram-probe.md)单独验证启动。

7.3.10 CSOT 的缩小方案可用 GCC 13.3 默认优化、LLD 19.1.1 和 `CONFIG_RELR=y`，在合并配置时加入 `# CONFIG_DEBUG_INFO_BTF is not set`，核对最终 `.config` 与工具链记录。关闭 BTF 会影响部分 eBPF 和跟踪功能。切换 `CONFIG_DEBUG_INFO_BTF_MODULES` 会改变模块结构布局，即使 `uname -r` 相同也要配套更新 initramfs 和根卷模块。

原生组装要求 `mkfs.btrfs --help` 列出 `--subvol`。Ubuntu 24.04 x86_64 自带版本缺少该选项时，可与 CI 一样预先校验并解包 Debian btrfs-progs 6.14-1。以下命令只需联网准备一次，工具目录须位于可信的 Linux 文件系统，后续在镜像命令的 `sudo` 后加 `env PATH="$tools/usr/sbin:$tools/usr/bin:/usr/sbin:/usr/bin:/sbin:/bin"`。

```bash
tools=/opt/umi-btrfs-6.14
sudo bash tools/build/stage-btrfs-progs.sh "$tools"
```

### 原生镜像缓存与校验

QCA6390 Wi-Fi 使用 linux-firmware 提交 `99d64b4f788c16e81b6550ef94f43c6b91cfad2d` 的
`amss.bin`、`m3.bin` 和 `board-2.bin`。组装时校验各文件摘要并保留上游 Notice，
来源记录写入 `qca6390-wifi.json`。成品校验检查实际文件。真机连接和扫描仍需验收。
离线构建设置 `UMI_QCA6390_FIRMWARE_DIR` 为包含上述三个文件及 `Notice.txt` 的本地目录。

各原生入口自动共用 `/var/cache/sm8250-umi/fnos`。可通过 `FNOS_CACHE_DIR` 指定 root 独占的绝对路径（权限 0700，不能含符号链接）。基础层含私有用户态和固件，勿上传或分发。建议与输出目录放在支持 reflink 的同一文件系统。普通 ext4 会复制数据，需为缓存、暂存和镜像各留空间。停止所有构建后可清理缓存，下一次按需重建。

- 每次校验锁定的用户态、固件及显式提供的依赖归档。基础层按来源、固件、音频与调制解调器要求、依赖摘要、工具版本和处理脚本分开保存。命中后校验目录内容与元数据，再复制到独立暂存目录。
- Iris 的 qcom-va-driver 单独缓存，核对源码、补丁、构建逻辑、工具链与开发库版本，复用前检查产物清单、ARM64 ELF 和文件摘要。离线输入要求不变。
- 每次重新应用设备 overlay 与服务策略，生成根 UUID，安装本次内核包的模块。创建 Btrfs 时一并建立两个可写子卷，随后执行一次只读完整性检查和一次只读 guestfs 审计。默认由 libguestfs 选择加速方式，仍可显式设置 `LIBGUESTFS_BACKEND_SETTINGS`。

构建日志中的 `cache hit` 和 `cache miss` 带各层的 SHA-256 键。验收和发布使用同一次组装输出及其 `SHA256SUMS`，重新组装会生成新的 UUID 和摘要。

校验 ISO 用户态归档并组装：

```bash
./tools/build/image.sh verify-userland /path/to/trimfs.tgz

sudo ./tools/build/image.sh native \
  /path/to/trimfs.tgz /path/to/umi-boot-donor.img \
  /path/to/firmware.tar "$FIRMWARE_SHA256" /path/to/new-output --repo "$RELEASE_REPO"

(cd /path/to/new-output && sha256sum -c SHA256SUMS)
```

`native` 只消耗已提升的内核；没有符合版本和 profile 的 Release 时停止。输出目录必须不存在。RootFS policy 会记录 ISO 与 `trimfs.tgz` 的锁定摘要，镜像校验会再次核对该来源。

固件归档只允许包含用户有权取得的 `qcom/`、`ath11k/` 常规文件和明确允许的 QCA6390 蓝牙固件。最低要求包括：

```text
qcom/sm8250/a650_zap.mbn
qcom/a650_gmu.bin
qcom/a650_sqe.fw
qcom/sm8250/xiaomi/elish/venus.mbn
qca/htbtfw20.tlv
qca/htnv20.bin
```

如有本机原厂的完整 ZAP 固件，可在同一校验归档中提供 `qcom/sm8250/xiaomi/umi/a650_zap.mbn` 代替通用文件。两者同时存在时优先使用 Umi 版本。构建将其装到 DTB 指定的通用路径，核对 initramfs 与 RootFS 的字节，并在 `firmware.json` 中记录 `zap_source`。摘要相同不能证明设备安全固件接受该文件，需真机复查 GPU 初始化和渲染。

已在 Umi 上出现 PAS 初始化失败的通用 ZAP 摘要会被构建拒绝。若持有有权使用的原厂 `a650_zap.mdt` 和 `a650_zap.b00` 至 `.b02`，可用以下命令重组为完整 MBN。工具保留签名段字节，输出输入及结果摘要。将结果放入上述 Umi 路径，并重新计算归档摘要。重组结果仍需真机 PAS 验证。

```bash
python3 distributions/fnos/scripts/assemble_umi_zap.py "$ZAP_DIRECTORY" "$NEW_ZAP_MBN"
```

构建记录固件归档和逐文件摘要。不复制 donor `/boot`，也不套用 U-Boot 或通用分区扩容逻辑。新镜像保持已审计的 Btrfs 顶层 ID 5 布局，并将同一根 UUID 写入 ABL 命令行、initramfs 和 fstab。

本地编译和镜像组装可串联：

```bash
sudo ./tools/build/image.sh native-local-debug \
  "$ISO_TRIMFS_TGZ" "$DONOR_BOOT" "$FIRMWARE_TAR" "$FIRMWARE_SHA256" "$NEW_OUTPUT" \
  --local-package "$PACKAGE" --source "$FULL_SHA" --linux-commit "$LINUX_SHA" \
  --profile csot --package-sha256 "$PACKAGE_SHA256"
```

CI 来源使用：

```bash
sudo ./tools/build/image.sh native-debug \
  "$ISO_TRIMFS_TGZ" "$DONOR_BOOT" "$FIRMWARE_TAR" "$FIRMWARE_SHA256" "$NEW_OUTPUT" \
  "$STOCK_DTBO" "$DTBO_INDEX" \
  --source-repo "$SOURCE_REPO" --source-branch main \
  --source "$FULL_SHA" --profile csot --run-id "$RUN_ID" \
  --run-attempt "$ATTEMPT" --package-sha256 "$PACKAGE_SHA256"
```

两者使用相同的 ISO 用户态摘要校验、DTBO 预检、布局及模块校验；镜像组装与真机安装分开执行。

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
